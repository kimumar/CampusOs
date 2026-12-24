"""Explicit provider recovery, never repeats a charge or ambiguous creation."""
import uuid
from django.db import transaction
from django.conf import settings
from django.utils import timezone
from .models import CampusBusinessSettings, ProviderPlanIntentM01,CommerceRenewalM01,PaystackRenewalInvoiceM01
from .commerce_m01 import paystack_mode
from .paystack_service import management_call,plan_management_allowed,verify,commerce_call
from .provider_recovery_rules_m01 import unique_plan,exact_plan,unique_agreement
from .payment_guard034 import receipt_matches
from .paystack_live_rules_m01 import code,subscription_identity


def complete_list(resource, *, customer=None):
    if resource not in ('plan','subscription') or (customer is not None and (resource!='subscription' or type(customer) is not int or not 0<customer<10**16)):raise ValueError('Invalid provider list scope')
    rows=[];expected_pages=None
    for page in range(1,21):
        suffix='' if customer is None else '&customer='+str(customer)
        batch,meta=management_call('GET',f'/{resource}?perPage=50&page={page}'+suffix,listing=True)
        pages=meta.get('pageCount')
        if type(pages) is not int or not 0<=pages<=20 or not isinstance(batch,list) or len(batch)>50:raise ValueError('Provider list incomplete; review required')
        if expected_pages is None:expected_pages=pages
        if pages!=expected_pages or (page<pages and len(batch)!=50) or (pages==0 and batch):raise ValueError('Provider pagination changed; review required')
        rows.extend(batch)
        if page>=pages:return rows
    raise ValueError('Provider pagination incomplete')


def prospective_plan_amount():
    from .business_m09 import current
    _,policy=current()
    local=CampusBusinessSettings.current()
    if (local.monthly_intro_price_ngn*100,local.monthly_price_ngn*100)!=(policy['intro_price_kobo'],policy['monthly_price_kobo']):
        raise ValueError('Local pricing projection differs from effective policy')
    return policy['monthly_price_kobo']


def provision(*, create=False):
    if not plan_management_allowed():raise ValueError('Plan provisioning disabled')
    mode=paystack_mode()
    expected_amount=prospective_plan_amount()
    configured_code=getattr(settings,'CW_PAYSTACK_MONTHLY_'+('LIVE' if mode=='live' else 'TEST')+'_PLAN','')
    if configured_code:
        from .commerce_rules_m01 import valid_plan
        configured_code=code(configured_code,'PLN')
        existing=management_call('GET','/plan/'+configured_code)
        expected_amount=prospective_plan_amount()
        if existing.get('domain')!=mode or not valid_plan(existing,code=configured_code,amount=expected_amount):raise ValueError('Configured plan mismatch')
        return configured_code
    with transaction.atomic():
        row,_=ProviderPlanIntentM01.objects.get_or_create(mode=mode,defaults={'name':'Campus Walk Plus Monthly '+uuid.uuid4().hex[:16]})
        row=ProviderPlanIntentM01.objects.select_for_update().get(pk=row.pk)
        name=row.name
    found=unique_plan(complete_list('plan'),name=name,mode=mode,amount_kobo=expected_amount)
    if found:
        checked=management_call('GET','/plan/'+found)
        if not exact_plan(checked,name=name,mode=mode,amount_kobo=expected_amount):raise ValueError('Fetched plan mismatch')
        with transaction.atomic():
            row=ProviderPlanIntentM01.objects.select_for_update().get(pk=row.pk)
            if row.provider_code and row.provider_code!=found:raise ValueError('Plan identity conflict')
            row.provider_code=found;row.state='verified';row.save(update_fields=['provider_code','state','checked_at'])
        return found
    if not create:raise ValueError('No matching plan found; no write performed')
    # Atomic compare-and-set; a lost remote response leaves a non-retryable intent.
    if not ProviderPlanIntentM01.objects.filter(pk=row.pk,state='new',provider_code='').update(state='creating',checked_at=timezone.now()):raise ValueError('Prior creation outcome unresolved; run lookup only')
    try:
        expected_amount=prospective_plan_amount()
        result=management_call('POST','/plan',{'name':name,'amount':expected_amount,'interval':'monthly','currency':'NGN'})
        if not exact_plan(result,name=name,mode=mode,amount_kobo=expected_amount):raise ValueError('Unexpected created plan')
        found=result['plan_code'];checked=management_call('GET','/plan/'+found)
        if not exact_plan(checked,name=name,mode=mode,amount_kobo=expected_amount):raise ValueError('Fetched plan mismatch')
        ProviderPlanIntentM01.objects.filter(pk=row.pk,state='creating').update(state='verified',provider_code=found,checked_at=timezone.now())
        return found
    except Exception:
        ProviderPlanIntentM01.objects.filter(pk=row.pk,state='creating').update(state='review',checked_at=timezone.now())
        raise


def recover_agreement(user):
    from .paystack_live_m01 import configured,student,pinned_agreement_plan,pin_agreement_plan,refresh
    if not configured() or not student(user):raise ValueError('Renewal recovery unavailable')
    row=CommerceRenewalM01.objects.select_related('receipt').filter(user=user,receipt__sandbox=False).order_by('-pk').first()
    if row is None:raise CommerceRenewalM01.DoesNotExist()
    if row.provider_code:return refresh(user)
    from datetime import timedelta
    if row.state not in ('creating','review') or row.checked_at>timezone.now()-timedelta(minutes=10):raise ValueError('Wait for the in-flight provider request')
    data=verify(row.receipt.reference);customer=data.get('customer') or {};auth=data.get('authorization') or {}
    if not row.receipt.expires_at:raise ValueError('Original authorization cannot be verified')
    from .paystack_live_rules_m01 import verified_card_identity
    verified_card_identity(data,ref=row.receipt.reference,amount_kobo=row.receipt.amount_kobo,email=user.email)
    cid=customer.get('id')
    expected=dict(customer_id=cid,customer_code=code(customer.get('customer_code'),'CUS'),authorization=code(auth.get('authorization_code'),'AUTH'),start=row.receipt.expires_at,amount_kobo=row.plan_amount_kobo if row.plan_amount_verified else None)
    if type(cid) is not int or cid<=0:raise ValueError('Customer ID required')
    from .provider_recovery_rules_m01 import agreement_match,recover_agreement_identity
    found,plan=recover_agreement_identity(complete_list('subscription',customer=cid),pinned_plan=pinned_agreement_plan(row),**expected)
    expected['plan']=plan
    checked=commerce_call('GET','/subscription/'+found)
    if not agreement_match(checked,**expected):raise ValueError('Fetched agreement mismatch')
    from .paystack_live_m01 import _require_consent_readback
    _require_consent_readback(row,checked)
    actual_amount=checked.get('amount')
    subscription_identity(checked,expected_code=found,email=user.email,plan=expected['plan'],amount_kobo=expected['amount_kobo'])
    if type(actual_amount) is not int or actual_amount<=0 or actual_amount%100:
        raise ValueError('Recovered provider agreement amount is invalid')
    with transaction.atomic():
        current=CommerceRenewalM01.objects.select_for_update().get(pk=row.pk)
        if current.checked_at!=row.checked_at or current.provider_code:raise ValueError('Concurrent recovery; refresh')
        if CommerceRenewalM01.objects.exclude(pk=row.pk).filter(provider_code=found).exists():raise ValueError('Provider agreement already assigned')
        current.provider_code=found
        pin_agreement_plan(current,expected['plan'])
        if not current.plan_amount_verified:
            current.plan_amount_kobo=actual_amount
            current.plan_amount_verified=True
        current.state='review'
        current.save(update_fields=['provider_code','plan_amount_kobo','plan_amount_verified','state','checked_at'])
    return refresh(user)


def recover_latest_invoice(row):
    from .paystack_live_m01 import configured,plan_code,enqueue_verified_signal
    from .paystack_live_rules_m01 import renewal_evidence
    if not configured() or not row.provider_code:raise ValueError('Verified agreement required')
    info=commerce_call('GET','/subscription/'+code(row.provider_code,'SUB'))
    from .paystack_live_m01 import verify_renewal_subscription_snapshot
    verify_renewal_subscription_snapshot(row,info)
    if not row.plan_amount_verified:raise ValueError('Verified renewal price snapshot required')
    from .commerce_closure_rules_m01 import invoice_candidates
    candidates=invoice_candidates(info,amount_kobo=row.plan_amount_kobo)
    if not candidates:return 'no_paid_invoice'
    for inv in candidates:
        if PaystackRenewalInvoiceM01.objects.filter(invoice_code=inv['invoice_code']).exists():continue
        return _recover_invoice(row,info,inv)
    return 'already_queued'


def _recover_invoice(row,info,inv):
    from .paystack_live_m01 import agreement_plan,enqueue_verified_signal
    from .paystack_live_rules_m01 import renewal_evidence
    txid=inv.get('transaction')
    if type(txid) is not int or not 0<txid<10**16:raise ValueError('Missing invoice transaction ID')
    tx=management_call('GET','/transaction/'+str(txid))
    from .paystack_live_rules_m01 import reference
    ref=reference(tx.get('reference'))
    data=verify(ref)
    renewal_evidence(info,data,invoice=code(inv.get('invoice_code'),'INV'),subscription_code=row.provider_code,ref=ref,email=row.user.email,plan=agreement_plan(row),now=timezone.now(),earliest=row.receipt.expires_at,amount_kobo=row.plan_amount_kobo)
    # Build a minimal signal only from independent verified provider reads.
    enqueue_verified_signal({'domain':'live','paid':True,'status':'success','amount':row.plan_amount_kobo,'invoice_code':inv['invoice_code'],'subscription':{'subscription_code':row.provider_code},'transaction':{'reference':ref}})
    return 'queued'


def reconcile_agreements(limit=10):
    from .paystack_live_m01 import configured,refresh
    from .paystack_service import PaystackUnavailable
    from datetime import timedelta
    from collections import Counter
    if not configured() or type(limit) is not int or not 1<=limit<=30:raise ValueError('Agreement reconciliation unavailable')
    counts=Counter()
    rows=list(CommerceRenewalM01.objects.select_related('user','receipt').filter(receipt__sandbox=False,checked_at__lte=timezone.now()-timedelta(hours=6)).order_by('checked_at','pk')[:limit])
    from .worker_run056y import checkpoint
    for row in rows:
        checkpoint()
        try:
            # Refresh selects the latest agreement; do not substitute it for a
            # historical agreement or repeatedly process another cohort.
            latest=CommerceRenewalM01.objects.filter(user_id=row.user_id,receipt__sandbox=False).order_by('-pk').values_list('pk',flat=True).first()
            if row.pk!=latest and row.state!='cancelled':
                counts['historical_review']+=1;continue
            current=row if row.state=='cancelled' else refresh(row.user)
            counts[current.state]+=1
            if current.provider_code:counts[recover_latest_invoice(current)]+=1
        except PaystackUnavailable:counts['unavailable']+=1
        except (ValueError,TypeError,KeyError):counts['review']+=1
        finally:CommerceRenewalM01.objects.filter(pk=row.pk,checked_at=row.checked_at).update(checked_at=timezone.now())
    return dict(counts)
