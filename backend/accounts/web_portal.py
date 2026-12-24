"""Public first-party web registration and Paystack checkout, using existing Django identity."""
import hashlib
import hmac
import json
import secrets
from datetime import timedelta
from uuid import uuid4
from django.conf import settings
from django.contrib.auth import authenticate, login, get_user_model
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import transaction, IntegrityError, DatabaseError
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect, csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST
from .models import (StudentUser, StudentProfile, ReferralPartner, PartnerReferralCode,
                     ReferralAttribution, SubscriptionPayment, SubscriptionEmailPreference, CampusBusinessSettings, StudentReferralCode, StudentReferralAttribution)
from .serializers import RegistrationSerializer
from .student_referrals import ensure_code
from .verification import issue, activate_code
from .auth_input_r106 import email_value, password_value
from .auth_throttles import browser_admit, LoginIPThrottle, RegisterThrottle, VerifyThrottle, VerificationAccountThrottle, ResendThrottle, ResendAccountThrottle, RecoveryAccountThrottle, password_verified
from django.views.decorators.cache import never_cache
from .brevo_mail import send_code
from .subscription_service import verify_recorded_payment
from .paystack_service import initialize, verify as provider_verify, PaystackUnavailable
from .payment_guard034 import webhook_reference
from .plan_rules056 import PLANS, availability, new_sale_price
from .commercial_m01 import intro_eligible, pending_intro, pending_checkout, competing_subscription

def _partner(code):
    code=(code or '').strip().upper()[:24]
    partner=ReferralPartner.objects.filter(code=code,active=True).first()
    if partner: return partner
    alias=PartnerReferralCode.objects.select_related('partner').filter(code=code,active=True,partner__active=True).first()
    return alias.partner if alias else None

def _render(request, **data):
    from .policy_runtime_m09 import prospective_display
    local=CampusBusinessSettings.current()
    version,policy,config=prospective_display(local)
    data.setdefault('monthly',config.monthly_price_ngn)
    data['intro_price']=config.monthly_intro_price_ngn
    data['standard_price']=config.monthly_price_ngn
    data.setdefault('quarterly',config.quarterly_price_ngn)
    data.setdefault('trial_days',config.trial_days)
    from .provider_prices_m10 import checkout_allowed
    from .payment_control_r176 import allows
    data['monthly_enabled']=allows('website') and availability(config)['monthly'] and checkout_allowed('paystack',policy_snapshot=(version,policy),local=local)
    data['quarterly_enabled']=availability(config)['quarterly']
    if data.get('screen')=='billing' and request.user.is_authenticated:
        from .browser_entitlement_r200 import current_student, snapshot as browser_snapshot
        try:
            request.user=current_student(request);data['browser_access']=browser_snapshot(request,request.user);data['browser_mode']='online'
        except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
        eligible=intro_eligible(request.user,policy=policy)
        base_monthly=config.monthly_intro_price_ngn if eligible else config.monthly_price_ngn
        data['monthly']=base_monthly
        data['intro_eligible']=eligible
        data['intro_pending']=eligible and pending_intro(request.user)
        data['checkout_pending']=pending_checkout(request.user)
        data['competing_subscription']=competing_subscription(request.user,provider='paystack')
        from cwic.access056 import decisions
        current_access=decisions(request.user,timezone.now())
        data['sponsored']=current_access['state']=='sponsored'
        data['active']=current_access['paid_access']
        data['subscription_state']=current_access['state']
        promo_code=(request.GET.get('promo_code','') if request.method=='GET' else '').strip().upper()
        promo_payload=None;data['promo_code']=promo_code;data['promo_error']='';data['promo_blocked']=False
        if promo_code:
            try:
                from .promotions_m15 import quote as promotion_quote
                promo_payload=promotion_quote(request.user,promo_code,base_monthly*100)
                data['monthly']=promo_payload['charged_amount_kobo']//100
                data['promo_discount_ngn']=promo_payload['discount_kobo']//100
                data['promo_applied']=True
            except (ValueError,TypeError):
                data['promo_error']='This promotion is unavailable or cannot be combined with your account rewards.'
                data['promo_blocked']=True
        data['quote']=signing.dumps({'account':str(request.user.pk),'monthly':base_monthly,'basis':'intro' if eligible else 'standard','promo':promo_payload},salt='cw-subscription-quote-v1')
        data['complimentary']=current_access['state'] in ('lifetime','complimentary')
        from .paystack_live_m01 import configured as live_renewals_configured
        data['live_renewals_available']=live_renewals_configured()
        from .commerce_m01 import sandbox_allowed,paystack_mode
        data['sandbox_checkout']=sandbox_allowed(request.user) and paystack_mode()=='test'
        from .paystack_service import checkout_configured
        from .opay_checkout_m51a import available as opay_available, sandbox_configured, subscription_terms
        from .models import CommerceReceiptM01
        data['opay_check_available']=sandbox_allowed(request.user) and sandbox_configured() and CommerceReceiptM01.objects.filter(user=request.user,provider='opay',sandbox=True,payment__isnull=False).exists()
        data['opay_available']=False
        if sandbox_allowed(request.user) and sandbox_configured(new=True):
            terms=subscription_terms(request.user,local)
            if terms is not None:
                basis,amount=terms
                data['opay_available']=opay_available(request.user,amount*100)
                data['opay_monthly']=amount
                data['opay_quote']=signing.dumps({'account':str(request.user.pk),'monthly':amount,'basis':basis,'promo':None},salt='cw-subscription-quote-v1')
        from .opay_live_m51a import available as opay_live_available
        data['opay_live_available']=opay_live_available(request.user,base_monthly*100) and not data['active']
        data['opay_live_check_available']=not settings.DEBUG and CommerceReceiptM01.objects.filter(user=request.user,provider='opay',sandbox=False,payment__isnull=False).exists()
        if data['opay_live_available']:
            live_promo=None if promo_payload is None else dict(promo_payload,provider='opay_web')
            data['opay_live_quote']=signing.dumps({'account':str(request.user.pk),'monthly':base_monthly,'basis':'intro' if eligible else 'standard','promo':live_promo},salt='cw-opay-live-quote-v1')
        data['checkout_available']=data['monthly_enabled'] and checkout_configured() and (paystack_mode()!='test' or data['sandbox_checkout'])
        if paystack_mode()=='live':
            from .provider_prices_m10 import checkout_allowed
            data['checkout_available']=bool(data['checkout_available'] and allows('website') and config.monthly_sales_enabled and checkout_allowed('paystack',base_monthly*100))
        if data['sandbox_checkout']:
            from .models import CommerceReceiptM01
            data['sandbox_existing']=CommerceReceiptM01.objects.filter(user=request.user,sandbox=True).exclude(provider='opay',payment__isnull=True).exists()
    if data.get('screen') in ('success','test_success','pending') and request.user.is_authenticated:
        from .browser_entitlement_r200 import current_student, snapshot as browser_snapshot
        from cwic.access056 import decisions
        try:
            request.user=current_student(request);data['browser_access']=browser_snapshot(request,request.user);data['browser_mode']='online'
            data['active']=decisions(request.user,timezone.now())['paid_access']
        except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable. Reopen billing to check your payment.')
    if data.get('screen')=='register':
        from .legal_acceptance_m11_r35 import registration_documents
        data['registration_documents']=registration_documents()
    response=render(request,'accounts/campus_join.html',data)
    if data.get('browser_access'):
        from .browser_entitlement_r200 import snapshot as browser_snapshot, unchanged
        try:
            if not unchanged(data['browser_access'],browser_snapshot(request)):return HttpResponseForbidden('Account or access changed. Reopen billing.')
        except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    return response

@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def join(request):
    from .business_m09 import current as business_policy
    _,business_policy_config=business_policy()
    if not business_policy_config['registration_enabled'] or business_policy_config['maintenance_mode']:
        return _render(request,screen='register',error='Registration is temporarily unavailable. Please try again later.')
    from .growth_campaigns_m03 import remember_campaign, attribute_campaign
    if request.method=='GET':
        remember_campaign(request)
        incoming=request.GET.get('ref','')
        if incoming and not request.session.get('cw_ref'):
            if _partner(incoming) or StudentReferralCode.objects.filter(code=incoming.strip().upper()[:24],user__is_active=True,user__email_verified=True,user__is_staff=False,user__is_superuser=False).exists(): request.session['cw_ref']=incoming.strip().upper()[:24]
        if request.user.is_authenticated and request.user.email_verified:
            return redirect('cw_welcome')
        return _render(request, screen='register', ref=request.session.get('cw_ref',''))
    if request.user.is_authenticated: return redirect('cw_billing')
    _, wait = browser_admit(request, RegisterThrottle)
    if wait: return _limited(request, "register", wait)
    payload={'email':request.POST.get('email','').strip(),'password':request.POST.get('password',''),
             'referral_code':request.session.get('cw_ref','')}
    serial=RegistrationSerializer(data=payload)
    if not serial.is_valid():return _render(request,screen='register',error='Please check your email and password. Use at least ten characters and a valid, unused email address.',ref=payload['referral_code'])
    with transaction.atomic():
        from .legal_acceptance_m11_r35 import registration_proof,record_registration,locked
        locked()
        CampusBusinessSettings.current()
        CampusBusinessSettings.objects.select_for_update().get(pk=1)
        _,business_policy_config=business_policy()
        if not business_policy_config["registration_enabled"] or business_policy_config["maintenance_mode"]:
            return _render(request,screen="register",error="Registration is temporarily unavailable.")
        supplied={k.removeprefix('legal_'):request.POST[k] for k in request.POST if k.startswith('legal_')}
        try:legal_ids=registration_proof(supplied)
        except ValueError:return _render(request,screen='register',error='Review and acknowledge the latest registration documents.',ref=payload['referral_code'])
        data=dict(serial.validated_data);code=data.pop('referral_code','')
        if StudentUser.objects.filter(email__iexact=data['email']).exists():
            return _render(request,screen='register',error='An account already exists. Sign in or recover access.')
        try:
            with transaction.atomic(): user=StudentUser.objects.create_user(**data)
        except IntegrityError:
            if StudentUser.objects.filter(email__iexact=data['email']).exists():
                return _render(request,screen='register',error='An account already exists. Sign in or recover access.')
            raise
        record_registration(user,legal_ids)
        StudentProfile.objects.create(user=user)
        ensure_code(user)
        partner=_partner(code)
        if partner: ReferralAttribution.objects.create(user=user,partner=partner)
        elif code:
            invite=StudentReferralCode.objects.filter(code=code,user__is_active=True,user__email_verified=True,user__is_staff=False,user__is_superuser=False).exclude(user=user).first()
            if invite:
                from .referral_binding_m13 import register_referral
                register_referral(user,invite.user)
        attribute_campaign(request,user)
        SubscriptionEmailPreference.objects.create(user=user,opted_in=request.POST.get('marketing')=='yes')
    request.session.pop('cw_growth_campaign',None)
    request.session['cw_verify_email']=user.email
    try:
        new_code=issue(user)
        if new_code is not None: send_code(user.email,new_code)
    except Exception:return _render(request,screen='verify',email=user.email,error='Account created but email delivery failed. You can request another code below.')
    return redirect('cw_join_verify')

@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def verify(request):
    email=request.session.get('cw_verify_email','')
    if not email:return redirect('cw_join')
    from .auth_throttles import AuthLinkReadThrottle
    classes = (AuthLinkReadThrottle,) if request.method=='GET' else (VerifyThrottle, VerificationAccountThrottle)
    _, wait = browser_admit(request, *classes, email=email)
    if wait: return _limited(request, 'verify', wait, email=email)
    if StudentUser.objects.filter(email__iexact=email,is_active=True,email_verified=True).exists():
        request.session.pop('cw_verify_email',None)
        return redirect('cw_join_login')
    if request.method=='GET':return _render(request,screen='verify',email=email)
    code=request.POST.get('code','').strip()
    user=StudentUser.objects.filter(email__iexact=email,is_active=True).first()
    user=activate_code(user,code) if user and len(code)==6 and code.isascii() and code.isdecimal() else None
    if not user:
        return _render(request,screen='verify',email=email,error='Invalid or expired code. Request a new verification code below.')
    del request.session['cw_verify_email']
    return redirect('cw_join_login')

@never_cache
@csrf_protect
@require_POST
def resend_verification(request):
    """Limited browser resend without revealing whether a student email exists."""
    email=request.session.get('cw_verify_email','')
    if not email:return redirect('cw_join')
    _, wait = browser_admit(request, ResendThrottle, ResendAccountThrottle, email=email)
    if wait: return _limited(request, 'verify', wait, email=email)
    user=StudentUser.objects.filter(email__iexact=email,is_active=True,email_verified=False).first()
    if user:
        try:
            new_code=issue(user)
            if new_code is not None: send_code(user.email,new_code)
        except Exception:
            import logging
            logging.getLogger(__name__).warning('Verification resend delivery unavailable')
    return _render(request,screen='verify',email=email,
        notice='If verification is pending, a code will be attempted when the resend interval permits.')

@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def web_login(request):
    if request.method=='GET':return _render(request,screen='login')
    email=email_value(request.POST.get('email')); password=request.POST.get('password')
    if not email or not password_value(password):
        return _render(request,screen='login',error='Invalid credentials.')
    adapter, wait=browser_admit(request,LoginIPThrottle,email=email,password=True)
    if wait: return _limited(request,'login',wait)
    user=authenticate(request,email=email,password=password)
    if user: password_verified(adapter)
    if not user or not user.is_active:
        return _render(request,screen='login',error='Invalid credentials.')
    if not user.email_verified:
        request.session['cw_verify_email']=user.email
        return redirect('cw_join_verify')
    login(request,user)
    return redirect('cw_welcome')

def _limited(request, screen, wait, **context):
    response=_render(request,screen=screen,error=f'Too many attempts. Retry in {wait} seconds.',**context)
    response.status_code=429
    response['Retry-After']=str(wait)
    return response

@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def forgot_password(request):
    if request.method=='GET':return _render(request,screen='forgot')
    email=email_value(request.POST.get('email'))
    _,wait=browser_admit(request,ResendThrottle,RecoveryAccountThrottle,email=email)
    if wait:return _limited(request,'forgot',wait)
    from .views import send_reset_if_active
    send_reset_if_active(request,email)
    return _render(request,screen='forgot',notice='If the account exists, we will attempt to send a reset link. Check your inbox or retry later.')

@login_required(login_url='/join/login/')
@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def billing(request):
    from .browser_entitlement_r200 import current_student
    try:user=current_student(request);request.user=user
    except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    if not user.email_verified or not user.is_active or user.is_staff or user.is_superuser:return redirect('cw_join_login')
    if request.method=='GET':return _render(request,screen='billing',active=bool((user.paid_until and user.paid_until>timezone.now()) or (user.google_paid_until and user.google_paid_until>timezone.now())),
        trial_end=user.trial_ends_at)
    if request.POST.get('action') == 'check_opay_live':
        from .opay_live_m51a import reconcile_for_user
        try: outcome=reconcile_for_user(user)
        except (ValueError,DatabaseError): outcome='review'
        user.refresh_from_db()
        return _render(request,screen='billing',notice='OPay payment verified.' if outcome=='verified' else 'OPay payment awaits reconciliation. Do not pay twice.')
    if request.POST.get('action') == 'check_opay_sandbox':
        from .opay_checkout_m51a import reconcile_for_user
        try: outcome=reconcile_for_user(user)
        except (ValueError,DatabaseError): outcome='review'
        return _render(request,screen='billing',notice=('OPay sandbox payment verified; no real access or earnings granted.' if outcome=='verified' else 'OPay sandbox payment awaits reconciliation. Do not pay twice.'))
    if request.POST.get('action') == 'check_payment':
        from .checkout_reconcile_m01 import unresolved_quotes, reconcile_one
        from .opay_checkout_m51a import pending as opay_pending, reconcile_for_user
        if opay_pending(user):
            if not settings.DEBUG:
                from .opay_live_m51a import reconcile_for_user as live_reconcile
                try: outcome=live_reconcile(user)
                except (ValueError,DatabaseError): outcome='review'
                user.refresh_from_db()
                return _render(request,screen='billing',notice='OPay payment verified.' if outcome=='verified' else 'OPay payment awaits reconciliation. Do not pay twice.')
            try: outcome=reconcile_for_user(user)
            except (ValueError,DatabaseError): outcome='review'
            return _render(request,screen='billing',notice=('OPay sandbox payment verified; no real access or earnings granted.' if outcome=='verified' else 'OPay sandbox payment awaits reconciliation. Do not pay twice.'))
        row = unresolved_quotes(user).order_by('checkout_checked_at','pk').first()
        if not row:
            return _render(request,screen='billing',notice='No unresolved provider checkout was found.')
        outcome = reconcile_one(row.pk, user_id=user.pk)
        if outcome == 'sandbox_verified':
            return _render(request,screen='test_success')
        if outcome == 'settled':
            user.refresh_from_db()
            return _render(request,screen='billing',active=bool((user.paid_until and user.paid_until>timezone.now()) or (user.google_paid_until and user.google_paid_until>timezone.now())),notice='Payment verified. Your paid access has been updated.')
        if outcome == 'retryable':
            return _render(request,screen='billing',notice='Provider confirmed the earlier payment failed. Review the current price before retrying.')
        return _render(request,screen='billing',notice='Payment is awaiting reconciliation. Do not pay twice; check again later or contact support.')
    if request.POST.get('provider','paystack')=='opay_live':
        from .opay_live_m51a import start as live_start
        try:
            if request.POST.get('plan')!='monthly':raise ValueError('Invalid plan')
            quote=signing.loads(request.POST.get('quote',''),salt='cw-opay-live-quote-v1',max_age=600)
            instructions=live_start(user,quote,request.POST.get('method',''))
            return _render(request,screen='billing',opay_instructions=instructions,opay_live_instructions=True)
        except (ValueError,signing.BadSignature,DatabaseError):
            return _render(request,screen='billing',error='OPay checkout unavailable or awaiting review. Do not pay twice.')
    if request.POST.get('provider','paystack')=='opay':
        from .opay_checkout_m51a import start
        try:
            if request.POST.get('plan')!='monthly':raise ValueError('Invalid plan')
            quote=signing.loads(request.POST.get('quote',''),salt='cw-subscription-quote-v1',max_age=600)
            instructions=start(user,quote,request.POST.get('method',''))
            return _render(request,screen='billing',opay_instructions=instructions)
        except (ValueError,signing.BadSignature,DatabaseError):
            return _render(request,screen='billing',error='OPay sandbox checkout unavailable or awaiting review. Do not pay twice.')
    if request.POST.get('provider','paystack')!='paystack':return HttpResponseBadRequest('Invalid payment provider.')
    from cwic.subscription_rules055i import snapshot
    if snapshot(user,timezone.now())['state'] in ('lifetime','complimentary','sponsored'):return _render(request,screen='billing',error='Your funded or complimentary access is already active.')
    plan=request.POST.get('plan','')
    if plan not in PLANS:return HttpResponseBadRequest('Invalid subscription plan.')
    from .commerce_m01 import sandbox_allowed,paystack_mode
    if paystack_mode()=='test' and not sandbox_allowed(user):return HttpResponseForbidden('Test payments require the configured sandbox account.')
    from .paystack_service import checkout_configured
    if not checkout_configured():return _render(request,screen='billing',error='New online checkout is not yet authorized. Existing access and payment reconciliation remain available.')
    callback=request.build_absolute_uri(reverse('cw_billing_return'))
    if not settings.DEBUG and not callback.startswith('https://'):
        return _render(request,screen='billing',error='HTTPS is required for live payments.')
    reference='cw_'+uuid4().hex
    raw=request.POST.get('quote','')
    quote=None
    if not raw:return _render(request,screen='billing',error='Review the current price before confirming.')
    if raw:
        try:quote=signing.loads(raw,salt='cw-subscription-quote-v1',max_age=600)
        except signing.BadSignature:return _render(request,screen='billing',error='Your price preview expired. Review the current price and try again.')
        if not isinstance(quote,dict) or quote.get('account')!=str(user.pk):return HttpResponseBadRequest('Invalid subscription quote.')
    if paystack_mode()=='live':
        pre_business=CampusBusinessSettings.current()
        pre_eligible=intro_eligible(user)
        try:
            pre_amount=new_sale_price(pre_business,plan,intro_eligible=pre_eligible)
            from .provider_prices_m10 import assert_checkout_current
            assert_checkout_current('paystack',pre_amount*100)
        except ValueError as exc:
            return _render(request,screen='billing',error=str(exc))
    CampusBusinessSettings.current()
    with transaction.atomic():
        user=get_user_model().objects.select_for_update().get(pk=user.pk)
        if not user.is_active or not user.email_verified or user.is_staff or user.is_superuser or snapshot(user,timezone.now())['state'] in ('lifetime','complimentary','sponsored'):
            return _render(request,screen='billing',error='New checkout is not available for this account.')
        business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
        from .remote_enforcement_m11_r36 import pending_required
        if pending_required(user,{'terms','privacy','subscription-refund'}):return redirect('cw_legal_acknowledge_r35')
        eligible=intro_eligible(user)
        basis='intro' if eligible else 'standard'
        from .models import CommerceReceiptM01
        if paystack_mode()=='test' and CommerceReceiptM01.objects.filter(user=user,sandbox=True).exclude(provider='opay',payment__isnull=True).exists():
            return _render(request,screen='billing',error='A verified sandbox receipt already exists. Manage the test subscription instead of paying again.')
        if competing_subscription(user,provider='paystack'):
            return _render(request,screen='billing',error='Another subscription or renewal is active or awaiting review. Resolve it before paying again.')
        if pending_checkout(user):
            return _render(request,screen='billing',error='A payment is awaiting reconciliation. Do not pay again. Check payment status or contact support.')
        try:base_amount=new_sale_price(business,plan,intro_eligible=eligible)
        except ValueError:return _render(request,screen='billing',error='This plan is unavailable for new purchases. Existing paid access remains unchanged.')
        if quote is None or quote.get('monthly')!=base_amount or quote.get('basis')!=basis:
            return _render(request,screen='billing',error='The price has changed. Review the new price before confirming.')
        from .provider_prices_m10 import checkout_allowed
        from .payment_control_r176 import allows
        if not allows('website') or not checkout_allowed('paystack',base_amount*100):
            return _render(request,screen='billing',error='The Paystack price is awaiting provider confirmation. New checkout is temporarily paused.')
        charged_amount=base_amount;promo_redemption=None
        promo_payload=quote.get('promo')
        if promo_payload:
            if plan!='monthly':return _render(request,screen='billing',error='Promotions apply only to the monthly plan.')
            try:
                from .promotions_m15 import quote as promotion_quote,reserve as reserve_promotion,bind_payment
                fresh_promo=promotion_quote(user,promo_payload.get('code',''),base_amount*100)
                if fresh_promo!=promo_payload:raise ValueError('Promotion quote changed')
                charged_amount=fresh_promo['charged_amount_kobo']//100
                promo_redemption=reserve_promotion(user,fresh_promo,reference)
            except (ValueError,TypeError,PermissionError):
                return _render(request,screen='billing',error='The promotion changed or its budget is exhausted. Review checkout again.')
        payment=SubscriptionPayment.objects.create(user=user,plan=plan,amount_ngn=charged_amount,quoted_amount_ngn=charged_amount,pricing_basis=basis,external_reference=reference)
        if promo_redemption:bind_payment(promo_redemption,payment)
    try:url=initialize(user.email,charged_amount*100,reference,callback)
    except PaystackUnavailable:return _render(request,screen='billing',error='Payment provider unavailable. Check the existing payment before trying again; do not pay twice.')
    return redirect(url)

def _confirm_payment(payment):
    from .payment_guard034 import checkout_witness,is_opay_reference
    if is_opay_reference(payment.external_reference):return False
    expected=checkout_witness(payment)
    data=provider_verify(payment.external_reference)
    from .commerce_m01 import record_paystack,paystack_mode,locked_checkout,settle_live_checkout
    if paystack_mode()=='test' or (isinstance(data,dict) and data.get('domain')=='test'):
        with transaction.atomic():
            payment=locked_checkout(payment.pk,expected)
            record_paystack(payment,data)
        return True
    from .provider_rules056 import confirmed_receipt
    if not confirmed_receipt(data,payment.external_reference,payment.amount_ngn*100,payment.user.email,require_live=(not settings.DEBUG or getattr(settings,"CW_SUBSCRIPTION_PROVIDER_ONLY",False))):
        return False
    with transaction.atomic():
        payment=locked_checkout(payment.pk,expected)
        if not confirmed_receipt(data,payment.external_reference,payment.amount_ngn*100,payment.user.email,require_live=(not settings.DEBUG or getattr(settings,"CW_SUBSCRIPTION_PROVIDER_ONLY",False) or paystack_mode()=='live')):
            return False
        if paystack_mode()=='live':settle_live_checkout(payment,'paystack',paystack_data=data)
        else:verify_recorded_payment(payment.pk,provider_confirmed=True)
    return True

@login_required(login_url='/join/login/')
@require_http_methods(['GET'])
def payment_return(request):
    from .browser_entitlement_r200 import current_student
    try:request.user=current_student(request)
    except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    reference=request.GET.get('reference','')
    payment=SubscriptionPayment.objects.select_related('user').filter(external_reference=reference,user=request.user).first()
    if not payment:return HttpResponseBadRequest('Unknown payment reference.')
    try:success=_confirm_payment(payment)
    except (PaystackUnavailable,ValueError):success=False
    from .commerce_m01 import paystack_mode
    return _render(request,screen=('test_success' if paystack_mode()=='test' else 'success') if success else 'pending')

@csrf_exempt
@require_POST
def paystack_webhook(request):
    try:
        ref=webhook_reference(request.body,request.headers.get('X-Paystack-Signature',''),getattr(settings,'PAYSTACK_SECRET_KEY',''))
    except PermissionError:
        return HttpResponseForbidden()
    except ValueError:
        return HttpResponseBadRequest()
    if not ref:
        # HMAC already validated above. Commercial checkout is distinct from subscriptions.
        envelope=json.loads(request.body);data=envelope.get('data')
        if envelope.get('event')=='charge.success' and isinstance(data,dict):
            from cwic.provider_rules055l import COMMERCIAL_REF
            reference=data.get('reference')
            if isinstance(reference,str) and COMMERCIAL_REF.fullmatch(reference):
                from .campaign_checkout_r66 import confirm_signed_charge
                from django.core.exceptions import ObjectDoesNotExist
                try:confirm_signed_charge(reference)
                except (PaystackUnavailable,ValueError,PermissionError,ObjectDoesNotExist):return HttpResponse(status=503)
                return HttpResponse(status=200)
        from .commerce_m01 import paystack_mode
        if paystack_mode()=='test':
            # The signature and size were already checked by webhook_reference.
            envelope=json.loads(request.body)
            data=envelope.get('data')
            if envelope.get('event')=='invoice.update' and isinstance(data,dict) and data.get('paid') is True:
                from .paystack_renewal_m01 import reconcile_test_invoice
                try:reconcile_test_invoice(data)
                except PaystackUnavailable:return HttpResponse(status=503)
                except (ValueError,TypeError,KeyError):return HttpResponse(status=409)
            return HttpResponse(status=200)
        from .paystack_live_m01 import configured as live_renewals_configured, enqueue_verified_signal, enqueue_lifecycle_hint
        if live_renewals_configured():
            envelope=json.loads(request.body)
            data=envelope.get('data')
            if envelope.get('event')=='invoice.update' and isinstance(data,dict) and data.get('paid') is True:
                try:
                    if enqueue_verified_signal(data):return HttpResponse(status=200)
                except (ValueError,TypeError,KeyError):return HttpResponse(status=409)
            try:
                if enqueue_lifecycle_hint(envelope.get('event'),data):return HttpResponse(status=200)
            except (ValueError,TypeError,KeyError):return HttpResponse(status=409)
        if getattr(settings,'CWIC_CANDIDATE_ENABLED',False):
            from cwic.provider_cases055l import enqueue
            try:enqueue(request.body,request.headers.get('X-Paystack-Signature',''),getattr(settings,'PAYSTACK_SECRET_KEY',''))
            except (PermissionError,ValueError):return HttpResponseBadRequest()
        return HttpResponse(status=200)
    payment=SubscriptionPayment.objects.select_related('user').filter(external_reference=ref).first()
    if payment:
        try:
            if not _confirm_payment(payment):return HttpResponse(status=503)
        except (PaystackUnavailable,ValueError):return HttpResponse(status=503)
    return HttpResponse(status=200)

@require_http_methods(['GET'])
def unsubscribe(request,token):
    try:uid=signing.loads(token,salt='cw-subscription-emails')
    except signing.BadSignature:return HttpResponseBadRequest('Invalid unsubscribe link.')
    SubscriptionEmailPreference.objects.filter(user_id=uid).update(opted_in=False)
    return HttpResponse('Subscription reminder emails are now disabled. Your Campus Walk account is unchanged.')


@csrf_exempt
@require_POST
def opay_webhook(request):
    if settings.DEBUG:
        from .opay_checkout_m51a import callback
    else:
        from .opay_live_m51a import callback
    try:outcome=callback(request.body)
    except PermissionError:return HttpResponseForbidden()
    except (ValueError,DatabaseError):return HttpResponse(status=409)
    return HttpResponse(status=503 if outcome=='superseded' else 200)
