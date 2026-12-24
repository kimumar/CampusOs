"""Android Publisher verification: isolated sandbox or explicitly gated live module."""
from urllib.parse import quote
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from .commerce_m01 import sandbox_allowed
from .commerce_rules_m01 import PACKAGE,PRODUCT,BASE_PLAN,INTRO_OFFER,account_binding,parse_google,token_digest
from .models import CommerceReceiptM01


class GoogleUnavailable(Exception): pass


def enabled(user):
    from .google_live_m01 import student
    return (sandbox_allowed(user) and getattr(settings,'CW_GOOGLE_BILLING_SANDBOX',False)) or student(user)


def binding(user):
    return account_binding(settings.SECRET_KEY,user.pk)


def publisher(method,path,body=None):
    # ADC is configured locally; never expose credential path, token or provider body in errors.
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    try:
        credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/androidpublisher'])
        with AuthorizedSession(credentials) as session:
            response=session.request(method,'https://androidpublisher.googleapis.com/androidpublisher/v3/applications/'+PACKAGE+path,json=body,timeout=15,allow_redirects=False)
            if response.status_code not in (200,204):raise GoogleUnavailable('Google Play verification unavailable')
            if len(response.content)>262144:raise GoogleUnavailable('Unexpected provider response')
            return response.json() if response.content else {}
    except Exception as exc:
        raise GoogleUnavailable('Google Play verification unavailable') from None


def google_status(user,*,promo_supported=False):
    from .commercial_m01 import intro_eligible, pending_checkout, competing_subscription, provider_switch_status
    from .models import CommerceRenewalM01
    from .google_live_m01 import student as live_student
    from .models import GooglePurchaseReservationM01
    from .business_m09 import current as business_policy
    version,business=business_policy()
    from .models import CampusBusinessSettings
    business_settings=CampusBusinessSettings.current()
    from .provider_prices_m10 import checkout_allowed
    price_ready=checkout_allowed('google',policy_snapshot=(version,business),local=business_settings)
    live=live_student(user)
    eligible=enabled(user)
    blocked=bool(user.has_complimentary_access or (user.paid_until and user.paid_until>timezone.now()) or pending_checkout(user) or CommerceRenewalM01.objects.filter(user=user).exclude(state='cancelled').exists())
    blocked=blocked or competing_subscription(user,provider='google') or bool(getattr(user,'google_paid_until',None) and user.google_paid_until>timezone.now()) or GooglePurchaseReservationM01.objects.filter(user=user,state='open').exists()
    if live:
        blocked=blocked or CommerceReceiptM01.objects.filter(user=user,provider='google',sandbox=False).exclude(state__in=['SUBSCRIPTION_STATE_EXPIRED','SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED','SUPERSEDED']).exists()
    # Existing sandbox Paystack records also block a simultaneous sandbox store purchase.
    blocked=blocked or CommerceReceiptM01.objects.filter(user=user,sandbox=True,expires_at__gt=timezone.now()).exists()
    from .platform_checkout_rules_m25c import google_play_purchase_policy
    distribution=getattr(settings,'CW_TRUST_DISTRIBUTION','store')
    purchase_mode=getattr(settings,'CW_GOOGLE_PLAY_PURCHASE_MODE','billing')
    from .payment_control_r176 import allows
    website_checkout_ready=False
    if distribution=='store' and purchase_mode=='consumption_only':
        from .paystack_service import checkout_configured as paystack_checkout_configured
        from .provider_prices_m10 import checkout_allowed as provider_checkout_allowed
        website_checkout_ready=bool(allows('website') and allows('paystack') and getattr(settings,'CW_SUBSCRIPTION_EXTERNAL_CHECKOUT',False)
            and paystack_checkout_configured()
            and provider_checkout_allowed('paystack',policy_snapshot=(version,business),local=business_settings))
    platform_policy=google_play_purchase_policy(
        distribution=distribution,
        mode=purchase_mode,
        public_url=getattr(settings,'CAMPUS_WALK_PUBLIC_URL','') if website_checkout_ready else '',
    )
    purchase_allowed=bool(allows('google') and eligible and platform_policy['new_purchases_allowed'] and not blocked
        and (not live or (business_settings.monthly_sales_enabled and business['new_sales_enabled'] and price_ready)))
    status={'enabled':eligible,'purchase_allowed':purchase_allowed,'purchase_mode':platform_policy['mode'],
        'purchase_suspended':not (allows('google') and platform_policy['new_purchases_allowed']),
        'website_upgrade_origin':platform_policy['website_upgrade_origin'],
        'price_confirmed':False,'local_price_ready':price_ready,'intro_price_kobo':business['intro_price_kobo'],
        'monthly_price_kobo':business['monthly_price_kobo'],'switch_state':provider_switch_status(user),
        'sandbox':not live,'account_binding':binding(user) if eligible else None,'product':PRODUCT,
        'base_plan':BASE_PLAN,'offer':INTRO_OFFER if business['intro_enabled'] and intro_eligible(user,policy=business) and not CommerceReceiptM01.objects.filter(user=user,provider='google',sandbox=True).exists() else None}
    if live and promo_supported and status['purchase_allowed'] and status['offer'] is None:
        from .google_promotion_r45 import available
        campaign=available(user,version,business)
        if campaign:
            status.update(offer=campaign.payload['offer'],offer_price_kobo=campaign.payload['charged_kobo'],promotion_campaign_id=campaign.pk)
    return status


def verify_purchase(user, token):
    from .google_live_m01 import student,verify_live
    if student(user):return verify_live(user,token)
    if not enabled(user):raise ValueError('Google Play sandbox unavailable')
    digest=token_digest(token)
    from .google_lifecycle_rules_r44 import refresh_witness,assert_refresh_unchanged
    prior=CommerceReceiptM01.objects.filter(provider='google',reference=digest).first()
    before=refresh_witness(prior)
    if prior and (prior.user_id!=user.pk or not prior.sandbox):raise ValueError('Receipt ownership conflict')
    from .commercial_m01 import intro_eligible
    data=publisher('GET','/purchases/subscriptionsv2/tokens/'+quote(token,safe=''))
    # Existing token can be reverified even after introductory eligibility changes.
    result=parse_google(data,binding(user),intro_allowed=bool(prior) or (intro_eligible(user) and not CommerceReceiptM01.objects.filter(user=user,provider='google').exists()),now=timezone.now())
    if not result['test']:raise ValueError('Live Google purchases are not authorized')
    with transaction.atomic():
        user=get_user_model().objects.select_for_update().get(pk=user.pk)
        if not sandbox_allowed(user) or not enabled(user):raise ValueError('Sandbox account changed')
        assert_refresh_unchanged(before,CommerceReceiptM01.objects.select_for_update().filter(provider='google',reference=digest).first())
        row,created=CommerceReceiptM01.objects.get_or_create(provider='google',reference=digest,defaults={'user':user,'sandbox':True,'token_digest':digest})
        if row.user_id!=user.pk or not row.sandbox:raise ValueError('Receipt ownership conflict')
        row.state=result['state'];row.expires_at=result['expiry'];row.save(update_fields=['state','expires_at','checked_at'])
    if result['access'] and not result['ack']:
        publisher('POST','/purchases/subscriptions/'+PRODUCT+'/tokens/'+quote(token,safe='')+':acknowledge',{})
    # No cash ledger or real paid_until; this is isolated provider acceptance evidence.
    return {'verified':True,'sandbox':True,'preview_access':result['access'],'expires_at':result['expiry'].isoformat() if result['expiry'] else None,'state':result['state'],'acknowledged':result['ack'] or result['access']}
