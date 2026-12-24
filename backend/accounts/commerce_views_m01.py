from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Sum, Count
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view,permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import CommerceReceiptM01,CommerceRenewalM01,StudentCommissionM01,GoogleNotificationM01
from .commerce_m01 import sandbox_allowed, start_test_renewal,cancel_test_renewal,refresh_test_renewal,commission_status
from .google_billing_m01 import google_status,verify_purchase,GoogleUnavailable
from .paystack_service import PaystackUnavailable

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def play_status(request):
    if not request.user.is_active or not request.user.email_verified:return Response(status=403)
    response=Response(google_status(request.user,promo_supported=request.query_params.get('promotion')=='1'));response['Cache-Control']='private, no-store';return response

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def play_verify(request):
    from .google_billing_m01 import enabled
    if not enabled(request.user) or (not settings.DEBUG and not request.is_secure()):return Response(status=403)
    if not isinstance(request.data,dict):return Response(status=400)
    try:return Response(verify_purchase(request.user,request.data.get('token')))
    except (ValueError,KeyError,TypeError):return Response({'detail':'Purchase could not be verified for this account.'},status=400)
    except GoogleUnavailable:return Response({'detail':'Google Play verification unavailable. Restore purchases later.'},status=503)

@never_cache
@login_required(login_url='/join/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def test_renewal(request):
    from .browser_entitlement_r200 import current_student,snapshot,unchanged
    from django.db import DatabaseError
    try:request.user=current_student(request);before=snapshot(request,request.user)
    except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    if not sandbox_allowed(request.user):return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        try:
            if request.POST.get('action')!='refresh' and request.POST.get('consent')!='yes':raise ValueError('Explicit consent required')
            if request.POST.get('action')=='refresh':refresh_test_renewal(request.user)
            elif request.POST.get('action')=='start':start_test_renewal(request.user,request.POST.get('reference',''),int(request.POST.get('consent_amount_kobo','0')))
            elif request.POST.get('action')=='cancel':cancel_test_renewal(request.user)
            else:raise ValueError('Invalid action')
            notice='Test subscription request recorded. No real money has been charged.'
        except (ValueError,PaystackUnavailable,CommerceRenewalM01.DoesNotExist):notice='Request not completed. Check the existing test subscription state before retrying.'
    from .policy_runtime_m09 import pricing_disclosure
    price=pricing_disclosure()['monthly_ngn']
    response=render(request,'accounts/commerce_test_m01.html',{'browser_access':before,'browser_mode':'online','notice':notice,'monthly_ngn':price,'monthly_kobo':price*100,'receipts':CommerceReceiptM01.objects.filter(user=request.user,provider='paystack',sandbox=True).order_by('-pk')[:20],'renewal':CommerceRenewalM01.objects.filter(user=request.user,receipt__sandbox=True).order_by('-pk').first()})
    try:
        if not unchanged(before,snapshot(request)):return HttpResponseForbidden('Account or access changed. Reopen billing.')
    except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    return response

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def owner_commerce(request):
    from .owner_views056 import owner
    if not owner(request):return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        import time
        from cwic.models import OwnerMFA,BankStatementLine
        from cwic.owner_mfa055d import verified
        from .models import CommerceRecoveryCaseM01
        from .commerce_recovery_cases_m01 import review_case
        if not request.is_secure() or not settings.CW_OWNER_MFA_REQUIRED or not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:return HttpResponseForbidden('Fresh owner MFA required.')
        try:
            if request.POST.get('action')=='opay_sandbox_readback' and request.POST.get('attest')=='yes':
                from .opay_checkout_m51a import owner_reconcile
                outcome=owner_reconcile(request.user,int(request.POST['id']))
                notice='OPay sandbox status check: '+outcome+'. No charge or financial posting initiated.'
            elif request.POST.get('action')=='review_case':
                review_case(request.user,int(request.POST['id']),request.POST['evidence'],note=request.POST['note'])
                notice='Evidence review recorded. No payment or reservation was changed.'
            elif request.POST.get('action')=='retry_reviewed_invoice' and request.POST.get('attest')=='yes':
                from .provider_resolution_r34 import requeue_invoice
                requeue_invoice(request.user,int(request.POST['id']),request.POST['evidence'],request.POST['note'])
                notice='Existing invoice queued for read-only provider verification. No debit initiated.'
            elif request.POST.get('action')=='google_proration_review_r47' and request.POST.get('attest')=='yes':
                from .google_proration_review_r47 import review
                review(request.user,int(request.POST['purchase']),request.POST['order_id'],request.POST['evidence'],request.POST['note'])
                notice='Reviewed provider-priced proration period recorded; no entitlement or bank change.'
            elif request.POST.get('action')=='google_earnings_stage_r47' and request.POST.get('attest')=='yes':
                from .google_earnings_stage_r47 import stage,MAX
                from zipfile import BadZipFile
                try:report=stage(request.user,request.FILES['earnings'].read(MAX+1))
                except BadZipFile as exc:raise ValueError('Invalid earnings archive') from exc
                notice='Report staged: '+report.payload['evidence']+'; unresolved orders queued for verification.'
            elif request.POST.get('action')=='google_earnings_import_r47' and request.POST.get('attest')=='yes':
                from django.utils.dateparse import parse_datetime
                from .google_earnings_import_r47 import ingest
                statement=request.POST.get('statement','').strip()
                ingest(request.user,request.POST['reference'],parse_datetime(request.POST['occurred_at']),int(statement) if statement else None,request.POST['evidence'])
                notice='Verified attachment parsed and exact Google payout recorded.'
            elif request.POST.get('action')=='google_itemised_r46' and request.POST.get('attest')=='yes':
                import json
                from django.utils.dateparse import parse_datetime
                from .google_itemised_settlement_r46 import allocate
                raw=request.POST['items']
                if len(raw)>240000:raise ValueError('Bounded Google earnings report required')
                statement=request.POST.get('statement','').strip()
                allocate(request.user,request.POST['reference'],parse_datetime(request.POST['occurred_at']),int(statement) if statement else None,request.POST['evidence'],json.loads(raw))
                notice='Reviewed itemised Google accounting recorded; no external transfer or cash reward was initiated.'
            elif request.POST.get('action')=='google_history_assisted_r46' and request.POST.get('attest')=='yes':
                from .google_history_assisted_r46 import recover
                recover(request.user,request.POST['order_id'],request.POST['student_id'],request.POST['evidence'],request.POST['note'])
                notice='Provider-confirmed historical identity recorded; no access or cash granted.'
            elif request.POST.get('action')=='google_settlement' and request.POST.get('attest')=='yes':
                from .google_settlement_m01 import allocate
                allocate(request.user,int(request.POST['statement']),[int(x) for x in request.POST['orders'].split(',')],request.POST['evidence'],refund_event_ids=[int(x.strip()) for x in request.POST.get('refund_event_ids','').split(',') if x.strip()])
                notice='Bank allocation and accounting journals recorded.'
            else:raise ValueError('Unknown action')
        except (ValueError,KeyError,TypeError,PermissionError,GoogleUnavailable,CommerceRecoveryCaseM01.DoesNotExist, BankStatementLine.DoesNotExist,ObjectDoesNotExist):notice='Evidence review rejected.'
    from .models import GoogleOrderM01,PaystackRenewalInvoiceM01,GooglePurchaseReservationM01
    from django.utils import timezone
    from .models import StudentUser,ProviderPlanIntentM01
    conflicts=StudentUser.objects.filter(google_paid_until__gt=timezone.now(),paid_until__gt=timezone.now()).count()
    unresolved_agreements=CommerceRenewalM01.objects.filter(receipt__sandbox=False,state__in=['review','creating','cancelling']).count()
    plans=list(ProviderPlanIntentM01.objects.values('mode','state','provider_code').order_by('mode'))
    orders=list(GoogleOrderM01.objects.values('state').annotate(count=Count('pk'),total=Sum('amount_kobo'),refund=Sum('refund_kobo'),net=Sum('developer_net_kobo')).order_by('state'))
    invoice_counts=list(PaystackRenewalInvoiceM01.objects.values('state').annotate(count=Count('pk')).order_by('state'))
    reservations=list(GooglePurchaseReservationM01.objects.values('state').annotate(count=Count('pk')).order_by('state'))
    groups=list(CommerceReceiptM01.objects.values('provider','sandbox','state').annotate(count=Count('pk'),total=Sum('amount_kobo')).order_by('provider','sandbox','state'))
    commissions=list(StudentCommissionM01.objects.values('state').annotate(count=Count('pk'),total=Sum('amount_kobo')).order_by('state'))
    from .models import CommerceRecoveryCaseM01
    cases=list(CommerceRecoveryCaseM01.objects.order_by('-updated_at').values('id','provider','kind','state','reference','occurrences','updated_at')[:100])
    from cwic.models import DomainEvent
    from .google_itemised_settlement_r46 import BATCH
    from .opay_checkout_m51a import owner_status as opay_status
    from .opay_bank_rules_m51a import redacted_credit_summary
    credit_domains={'finance.opay_subscription_bank_credit_m51a':'Subscription','finance.opay_reviewed_single_credit_m51a':'Commercial','finance.opay_sponsor_credit_m51a':'Sponsorship'}
    opay_credit_reviews=[]
    for entry in DomainEvent.objects.filter(kind__in=tuple(credit_domains)).order_by('-pk').values('pk','kind','payload','created_at')[:50]:
        amounts=redacted_credit_summary(entry['payload'])
        opay_credit_reviews.append({'id':entry['pk'],'domain':credit_domains[entry['kind']],'created_at':entry['created_at'],'amounts':amounts})
    from .provider_finance_summary_m51a import subscription_summary
    return render(request,'accounts/commerce_owner_m01.html',{'subscription_summary':subscription_summary(),'opay_status':opay_status(),'opay_credit_reviews':opay_credit_reviews,'opay_receipts':list(CommerceReceiptM01.objects.filter(provider='opay',sandbox=True).order_by('-checked_at','-pk').values('pk','state','amount_kobo','checked_at','payment_id')[:50]),'earnings_reports':DomainEvent.objects.filter(kind='finance.google_earnings_staged_r47').order_by('-pk')[:20],'itemised_batches':DomainEvent.objects.filter(kind=BATCH).order_by('-pk')[:50],'notice':notice,'cases':cases,'plans':plans,'conflicts':conflicts,'unresolved_agreements':unresolved_agreements,'orders':orders,'invoice_counts':invoice_counts,'reviewed_invoices':list(PaystackRenewalInvoiceM01.objects.filter(state='review',renewal__receipt__sandbox=False,payment__isnull=True).order_by('pk').values('pk','attempts')[:100]),'reservations':reservations,'groups':groups,'commissions':commissions,'renewals':list(CommerceRenewalM01.objects.values('state').annotate(count=Count('pk'))),'mode':getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled'),'notification_counts':list(GoogleNotificationM01.objects.values('state').annotate(count=Count('pk')).order_by('state'))})

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def student_earnings(request):
    if not request.user.is_active or not request.user.email_verified:return Response(status=403)
    rows=StudentCommissionM01.objects.filter(referrer=request.user).select_related('receipt')
    from collections import defaultdict
    totals=defaultdict(lambda:{'amount_kobo':0,'count':0})
    for row in rows.iterator(chunk_size=100):
        item=totals[commission_status(row)];item['amount_kobo']+=row.amount_kobo;item['count']+=1
    from .withdrawals_m01 import wallet,enabled,valid_student
    from .personal_policy_m13 import public_terms
    response=Response({'personal_terms':public_terms(request.user),'wallet':wallet(request.user),'mode':getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled'),'currency':'NGN','balances':[{'state':k,**v} for k,v in totals.items()],'withdrawals_enabled':enabled() and valid_student(request.user)});response['Cache-Control']='private, no-store';return response

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
def withdrawals(request):
    from .withdrawals_m01 import wallet,enabled,valid_student,request_withdrawal
    from .models import StudentWithdrawalM01
    if not valid_student(request.user):return Response(status=403)
    if request.method=='POST':
        if not request.is_secure():return Response({'detail':'Secure HTTPS connection required.'},status=403)
        if not isinstance(request.data,dict):return Response(status=400)
        try:row=request_withdrawal(request.user,request.data.get('amount_kobo'),request.data.get('request_key'),request.data.get('bank_code'),request.data.get('account_number'),policy_revision=request.data.get('policy_revision'))
        except ValueError as exc:return Response({'detail':str(exc)},status=400)
        except PermissionError:return Response(status=403)
        response=Response({'id':row.pk,'state':row.state,'amount_kobo':row.amount_kobo})
    else:
        response=Response({**wallet(request.user),'enabled':enabled(),'requests':list(StudentWithdrawalM01.objects.filter(referrer=request.user).order_by('-pk').values('id','state','amount_kobo','created_at','destination_bank','destination_last4','minimum_kobo_at_request','minimum_activation_id')[:50])})
    response['Cache-Control']='private, no-store';return response

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def owner_withdrawals(request):
    import time
    from cwic.models import OwnerMFA,BankStatementLine
    from cwic.owner_mfa055d import verified
    from .owner_views056 import owner
    from .models import StudentWithdrawalM01,StudentUser
    from .withdrawals_m01 import review,confirm,wallet,enabled,verify_beneficiary,pretransfer,record_returned_cash
    if not owner(request):return HttpResponseForbidden()
    notice=''
    if request.method=='POST':
        if not request.is_secure():return HttpResponseForbidden('Secure HTTPS connection required.')
        if not settings.CW_OWNER_MFA_REQUIRED or not verified(request,OwnerMFA.objects.filter(user=request.user).first()) or time.time()-request.session['cw_owner_mfa']['at']>300:return HttpResponseForbidden('Fresh owner MFA required.')
        try:
            from django.db import transaction
            from cwic.owner_mfa055d import locked_owner_write
            with transaction.atomic():
                if not locked_owner_write(request):return HttpResponseForbidden('Owner authorization changed.')
                action=request.POST['action'];pk=int(request.POST['id']) if action!='return_cash' else None
                if request.POST.get('attest')!='yes':raise ValueError('Owner attestation required.')
                if action=='return_cash':record_returned_cash(request.user,__import__('uuid').UUID(request.POST['referrer']),int(request.POST['statement']),request.POST['evidence'],int(request.POST['withdrawal_id']) if request.POST.get('withdrawal_id') else None)
                elif action=='verify':verify_beneficiary(request.user,pk,expected_name=request.POST.get('expected_name'),bank_code=request.POST.get('bank_code'),account_number=request.POST.get('account_number'),evidence=request.POST.get('destination_evidence',''),method=request.POST.get('verification_method',''),attested=True)
                elif action=='pretransfer':pretransfer(request.user,pk)
                elif action=='confirm':confirm(request.user,pk,int(request.POST['statement']),request.POST.get('evidence',''),bank_code=request.POST.get('bank_code'),account_number=request.POST.get('account_number'))
                else:review(request.user,pk,action,True,bank_code=request.POST.get('bank_code'),account_number=request.POST.get('account_number'),destination_evidence=request.POST.get('destination_evidence',''))
            notice='Current transfer checks passed. Recheck before sending; no bank transfer initiated.' if action=='pretransfer' else 'Withdrawal record updated. No bank transfer was initiated.'
        except PermissionError:return HttpResponseForbidden('Owner authorization changed.')
        except (ValueError,KeyError,PaystackUnavailable,StudentWithdrawalM01.DoesNotExist,BankStatementLine.DoesNotExist,StudentUser.DoesNotExist):notice='Request rejected. Check current state, evidence, amount and authorization.'
    rows=StudentWithdrawalM01.objects.select_related('referrer').order_by('-pk')[:100]
    from cwic.models import DomainEvent
    recovery=list(DomainEvent.objects.filter(kind='finance.student_referral_recovery').order_by('-pk').values('created_at','payload')[:50])
    from .withdrawal_policy_m14 import active_minimum
    return render(request,'accounts/withdrawals_owner_m01.html',{'minimum_kobo':active_minimum()[1],'rows':rows,'notice':notice,'enabled':enabled(),'recovery':recovery})


@never_cache
@login_required(login_url='/join/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def live_renewal(request):
    from .browser_entitlement_r200 import current_student,snapshot,unchanged
    from django.db import DatabaseError
    try:request.user=current_student(request);before=snapshot(request,request.user)
    except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    from .paystack_live_m01 import configured,student,start,refresh,cancel
    from django.utils import timezone
    if not configured() or not student(request.user) or not request.is_secure():return HttpResponseForbidden()
    from .policy_runtime_m09 import pricing_disclosure
    price=pricing_disclosure()
    notice=''
    if request.method=='POST':
        try:
            action=request.POST.get('action')
            if action=='refresh':refresh(request.user)
            elif action in ('start','cancel') and request.POST.get('consent')=='yes':
                if action=='start':
                    if request.POST.get('monthly_kobo')!=str(price['monthly_ngn']*100):raise ValueError('Price changed; review renewal consent again')
                    start(request.user,request.POST.get('reference',''),expected_amount_kobo=price['monthly_ngn']*100,explicit_consent=True)
                else:cancel(request.user)
            else:raise ValueError('Explicit consent required')
            notice='Recurring payment state updated. Check the provider status below.'
        except (ValueError,PaystackUnavailable,CommerceRenewalM01.DoesNotExist):
            notice='Request not completed. Do not repeat an uncertain request; refresh status or contact support.'
    response=render(request,'accounts/commerce_live_m01.html',{'browser_access':before,'browser_mode':'online','notice':notice,'price':price,'receipts':CommerceReceiptM01.objects.filter(user=request.user,provider='paystack',sandbox=False,payment__verified=True,expires_at__gt=timezone.now()).order_by('-pk')[:10],'renewal':CommerceRenewalM01.objects.filter(user=request.user,receipt__sandbox=False).order_by('-pk').first()})
    try:
        if not unchanged(before,snapshot(request)):return HttpResponseForbidden('Account or access changed. Reopen billing.')
    except (PermissionError,DatabaseError):return HttpResponseForbidden('Current account unavailable.')
    return response


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def play_reserve(request):
    from .google_live_m01 import reserve
    if not request.is_secure():return Response(status=403)
    try:return Response(reserve(request.user,expected=request.data or None))
    except GoogleUnavailable:return Response({'detail':'Google Play quote unavailable.'},status=503)
    except (ValueError,TypeError,KeyError):return Response({'detail':'Resolve the existing subscription or checkout first.'},status=409)
