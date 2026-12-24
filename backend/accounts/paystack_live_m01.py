"""Live Paystack recurring consent and durable renewal posting. Default OFF.
Never issues a new debit during reconciliation; provider creates scheduled charges.
Existing verified payment service remains the sole Paystack entitlement writer.
"""
import hashlib
from collections import Counter
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError
from django.utils import timezone
from django.db.models import Q,F
from .models import CommerceRenewalM01,CommerceReceiptM01,SubscriptionPayment,PaystackRenewalInvoiceM01,CampusBusinessSettings
from .commerce_m01 import record_paystack,paystack_mode
from .paystack_service import commerce_call,verify,PaystackUnavailable
from .commercial_m01 import competing_subscription,pending_checkout
from .paystack_live_rules_m01 import (code,subscription_identity,invoice_signal,renewal_evidence,
    verified_card_identity,covered_month,consent_identity,readback_consent_matches,lifecycle_signal)
from .commerce_rules_m01 import valid_plan
from .payment_guard034 import receipt_matches
from .subscription_service import verify_recorded_payment


def configured():
    return bool(not settings.DEBUG and getattr(settings,'CW_PAYSTACK_LIVE_RENEWALS',False) and paystack_mode()=='live' and getattr(settings,'CW_SUBSCRIPTION_PROVIDER_ONLY',False) and getattr(settings,'CW_TRUST_REQUIRED',False) and getattr(settings,'CW_OWNER_MFA_REQUIRED',False) and getattr(settings,'CWIC_CANDIDATE_ENABLED',False) and getattr(settings,'CW_PAYSTACK_MONTHLY_LIVE_PLAN',''))


def plan_code():
    return code(settings.CW_PAYSTACK_MONTHLY_LIVE_PLAN,'PLN')


def pinned_agreement_plan(renewal):
    from cwic.models import DomainEvent
    event=DomainEvent.objects.filter(key=f'm10-paystack-plan:{renewal.pk}').first()
    if event is None:return None
    if event.kind!='business.paystack_agreement_plan_r34' or event.payload.get('renewal')!=renewal.pk:
        raise ValueError('Agreement plan evidence conflict')
    return code(event.payload.get('plan'),'PLN')


def agreement_plan(renewal):
    """A provider plan rotation must not reinterpret an existing agreement."""
    return pinned_agreement_plan(renewal) or plan_code()


def pin_agreement_plan(renewal, plan):
    from cwic.services import record_event
    record_event(key=f'm10-paystack-plan:{renewal.pk}',kind='business.paystack_agreement_plan_r34',payload={'renewal':renewal.pk,'plan':code(plan,'PLN')})


def _consent_key(row):
    return f'paystack-mandate-consent-r351:{row.pk}'


def _require_consent_readback(row, data):
    from cwic.models import DomainEvent
    event=DomainEvent.objects.filter(key=_consent_key(row)).first()
    if event is None:return  # Historical agreements retain prior evidence; never retrofit consent.
    expected=event.payload
    if (event.kind!='finance.paystack_card_mandate_r351' or expected.get('renewal')!=row.pk
            or expected.get('receipt')!=row.receipt_id or expected.get('account')!=str(row.user_id)
            or expected.get('amount_kobo')!=row.plan_amount_kobo or expected.get('plan')!=pinned_agreement_plan(row)
            or not readback_consent_matches(data,binding=expected.get('binding'))):
        raise ValueError('Provider agreement differs from authorized card mandate')


def verify_agreement_identity(renewal,data,*,amount_kobo):
    """Verify known subscription identity, including legacy plan rotation.

    For a pre-pin legacy agreement, a different plan code requires independent
    original payment/customer/authorization/start evidence, never just email.
    """
    pinned=pinned_agreement_plan(renewal)
    plan=pinned or plan_code()
    actual_plan=code((data.get('plan') or {}).get('plan_code'),'PLN')
    if not pinned and actual_plan!=plan:
        from .provider_recovery_rules_m01 import agreement_match
        original=verify(renewal.receipt.reference)
        customer=original.get('customer') or {};auth=original.get('authorization') or {}
        cid=customer.get('id')
        if (type(cid) is not int or cid<=0 or original.get('domain')!='live' or
            not receipt_matches(original,renewal.receipt.reference,renewal.receipt.amount_kobo,renewal.user.email) or
            not renewal.receipt.expires_at or not agreement_match(data,customer_id=cid,
                customer_code=code(customer.get('customer_code'),'CUS'),plan=actual_plan,
                authorization=code(auth.get('authorization_code'),'AUTH'),start=renewal.receipt.expires_at,amount_kobo=amount_kobo)):
            raise ValueError('Historical agreement plan cannot be independently verified')
        plan=actual_plan
    identity=subscription_identity(data,expected_code=renewal.provider_code,email=renewal.user.email,plan=plan,amount_kobo=amount_kobo)
    _require_consent_readback(renewal,data)
    with transaction.atomic():
        locked=CommerceRenewalM01.objects.select_for_update().get(pk=renewal.pk)
        if locked.provider_code!=renewal.provider_code or locked.receipt_id!=renewal.receipt_id:
            raise ValueError('Agreement identity changed')
        pin_agreement_plan(locked,plan)
    return identity


def student(user):
    return user.is_active and user.email_verified and not user.is_staff and not user.is_superuser


def verify_renewal_subscription_snapshot(renewal, data):
    """Verify identity and pin an unverified legacy amount from provider readback.

    The nested plan may carry a newer catalogue amount. The subscription-level
    amount is the subscriber's actual committed recurring amount.
    """
    expected = renewal.plan_amount_kobo if renewal.plan_amount_verified else None
    customer_code = verify_agreement_identity(renewal,data,amount_kobo=expected)
    actual = data.get('amount') if isinstance(data, dict) else None
    if type(actual) is not int or actual <= 0 or actual % 100:
        raise ValueError('Provider subscription amount is not a whole-naira NGN amount')
    if renewal.plan_amount_verified:
        if renewal.plan_amount_kobo != actual:
            raise ValueError('Verified subscriber price changed at provider; owner review required')
        return customer_code
    with transaction.atomic():
        current = CommerceRenewalM01.objects.select_for_update().get(pk=renewal.pk)
        if current.provider_code != renewal.provider_code:
            raise ValueError('Provider agreement changed during price reconciliation')
        if current.plan_amount_verified:
            if current.plan_amount_kobo != actual:
                raise ValueError('Concurrent provider price reconciliation conflict')
        else:
            prior = current.plan_amount_kobo
            current.plan_amount_kobo = actual
            current.plan_amount_verified = True
            current.save(update_fields=['plan_amount_kobo','plan_amount_verified','checked_at'])
            from .business_m09 import audit
            audit('legacy_paystack_renewal_price_verified', {
                'renewal_id': current.pk,
                'previous_unverified_kobo': prior,
                'provider_amount_kobo': actual,
                'provider_code_sha256': hashlib.sha256(current.provider_code.encode()).hexdigest(),
                'money_moved': False,
            })
    renewal.plan_amount_kobo = actual
    renewal.plan_amount_verified = True
    renewal.checked_at = current.checked_at
    return customer_code


def start(user,ref,*,expected_amount_kobo,explicit_consent=False):
    if not configured() or not student(user) or explicit_consent is not True:
        raise ValueError('Explicit recurring billing consent required')
    receipt=CommerceReceiptM01.objects.select_related('payment','payment__user').filter(user=user,provider='paystack',reference=ref,sandbox=False,payment__verified=True,payment__plan='monthly').first()
    business=CampusBusinessSettings.current()
    if type(expected_amount_kobo) is not int or expected_amount_kobo!=business.monthly_price_ngn*100:raise ValueError('Renewal consent price changed')
    from .provider_prices_m10 import checkout_allowed,assert_checkout_current
    from .payment_guard034 import historical_receipt_witness
    from cwic.models import PaymentReversal055k
    if (not receipt or not business.monthly_sales_enabled or user.has_complimentary_access
            or not checkout_allowed('paystack',expected_amount_kobo) or not covered_month(
                service_start=receipt.payment.service_starts_at,service_end=receipt.payment.service_ends_at,
                paid_until=user.paid_until,receipt_expiry=receipt.expires_at,now=timezone.now())):
        raise ValueError('Current verified monthly payment required')
    witness=historical_receipt_witness(receipt)
    if PaymentReversal055k.objects.filter(payment_id=receipt.payment_id).exists():raise ValueError('Reversed receipt cannot authorize renewal')
    price_quote=assert_checkout_current('paystack',expected_amount_kobo)
    plan=plan_code();plan_data=commerce_call('GET','/plan/'+plan)
    if plan_data.get('domain')!='live' or not valid_plan(plan_data,code=plan,amount=expected_amount_kobo):raise ValueError('Plan mismatch')
    data=verify(ref)
    cid,customer_code,authorization=verified_card_identity(data,ref=ref,amount_kobo=receipt.amount_kobo,email=user.email)
    previous=CommerceRenewalM01.objects.filter(user=user,receipt__sandbox=False).order_by('-pk').first()
    if previous:
        if previous.state!='cancelled' or not previous.provider_code:raise ValueError('Existing agreement requires reconciliation')
        old=commerce_call('GET','/subscription/'+code(previous.provider_code,'SUB'))
        verify_agreement_identity(previous,old,amount_kobo=None)
        if old.get('status') not in ('cancelled','complete','completed'):raise ValueError('Prior agreement not confirmed terminal')
        if previous.receipt_id==receipt.pk:raise ValueError('A new verified payment and consent are required for restart')
    with transaction.atomic():
        current_business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
        from .business_m09 import current
        active,_=current()
        if (not configured() or (active.pk if active else None)!=price_quote['policy_id'] or plan!=plan_code()
                or current_business.monthly_price_ngn*100!=expected_amount_kobo or not checkout_allowed('paystack',expected_amount_kobo)):
            raise ValueError('Renewal consent or policy changed')
        # Existing settlement and reversal lock order: business → payment → account → receipt.
        payment=SubscriptionPayment.objects.select_for_update().get(pk=receipt.payment_id)
        user=get_user_model().objects.select_for_update().get(pk=user.pk)
        receipt=CommerceReceiptM01.objects.select_for_update().get(pk=receipt.pk)
        receipt.payment=payment;payment.user=user
        from .remote_enforcement_m11_r36 import pending_required
        if (historical_receipt_witness(receipt)!=witness or not covered_month(service_start=payment.service_starts_at,
                service_end=payment.service_ends_at,paid_until=user.paid_until,receipt_expiry=receipt.expires_at,now=timezone.now())
                or PaymentReversal055k.objects.filter(payment_id=payment.pk).exists()):raise ValueError('Mandate anchor changed')
        if pending_required(user,{'terms','privacy','subscription-refund'}):raise ValueError('Review current published policies before authorizing new billing')
        if not student(user) or user.has_complimentary_access or competing_subscription(user,provider='paystack') or pending_checkout(user):raise ValueError('Resolve existing access or checkout first')
        # One reservation per account; ambiguous provider writes are never repeated.
        latest=CommerceRenewalM01.objects.filter(user=user,receipt__sandbox=False).order_by('-pk').first()
        if (latest.pk if latest else None)!=(previous.pk if previous else None) or (latest and (latest.state!='cancelled' or latest.checked_at!=previous.checked_at)):raise ValueError('Agreement changed during restart check')
        if PaystackRenewalInvoiceM01.objects.filter(renewal__user=user).exclude(state='posted').exists():raise ValueError('Resolve historical invoices before restarting')
        from .commerce_m01 import claim_paystack_identity
        claim_paystack_identity(domain='live',provider_id=data['id'],reference=ref,amount_kobo=receipt.amount_kobo,account=user.pk)
        row=CommerceRenewalM01.objects.create(user=user,receipt=receipt,plan_amount_kobo=expected_amount_kobo,plan_amount_verified=True)
        pin_agreement_plan(row,plan)
        from cwic.services import record_event
        record_event(key=_consent_key(row),kind='finance.paystack_card_mandate_r351',payload={
            'renewal':row.pk,'receipt':receipt.pk,'account':str(user.pk),'amount_kobo':expected_amount_kobo,
            'plan':plan,'consent_at':row.consent_at.isoformat(),'transaction_id':data['id'],
            'binding':consent_identity(customer_id=cid,customer_code=customer_code,authorization=authorization,starts_at=receipt.expires_at)})
    try:
        result=commerce_call('POST','/subscription',{'customer':customer_code,'authorization':authorization,'plan':plan,'start_date':receipt.expires_at.isoformat()})
        if result.get('domain')!='live':raise ValueError('Unexpected creation response')
        provider_code=code(result.get('subscription_code'),'SUB')
        # Keep creating reservation until independent readback has completed.
        row.provider_code=provider_code;row.save(update_fields=['provider_code','checked_at'])
        if result.get('amount')!=expected_amount_kobo:raise ValueError('Unexpected creation amount; provider identity retained for review')
        checked=commerce_call('GET','/subscription/'+provider_code)
        verify_agreement_identity(row,checked,amount_kobo=expected_amount_kobo)
        if checked.get('status')!='active':raise ValueError('Provider agreement needs review')
        row.state='active';row.save(update_fields=['state','checked_at'])
    except Exception:
        row.state='review';row.save(update_fields=['state','checked_at']);raise
    return row


def refresh(user):
    if not configured() or not student(user):raise ValueError('Recurring billing unavailable')
    row=CommerceRenewalM01.objects.select_related('receipt').filter(user=user,receipt__sandbox=False).order_by('-pk').first()
    if row is None:raise CommerceRenewalM01.DoesNotExist()
    if row.state in ('creating','cancelling','cancel_review') and row.checked_at>timezone.now()-timedelta(minutes=10):raise ValueError('Provider operation in progress')
    if not row.provider_code:
        from .provider_recovery_m01 import recover_agreement
        return recover_agreement(user)
    provider_code=code(row.provider_code,'SUB')
    data=commerce_call('GET','/subscription/'+provider_code)
    verify_agreement_identity(row,data,amount_kobo=None)
    price_drift=row.plan_amount_verified and data.get('amount')!=row.plan_amount_kobo
    if not price_drift:verify_renewal_subscription_snapshot(row,data)
    mapping={'active':'active','non-renewing':'cancel_requested','cancelled':'cancelled','complete':'cancelled','completed':'cancelled','attention':'review'}
    state=mapping.get(data.get('status'))
    if not state:raise ValueError('Unknown provider state')
    if price_drift:state='review'
    # Terminal provider status alone is insufficient: a previously paid invoice
    # must be posted or explicitly reviewed before allowing another gateway.
    if state=='cancelled':
        from .commerce_closure_rules_m01 import invoice_candidates
        codes={x['invoice_code'] for x in invoice_candidates(data,amount_kobo=row.plan_amount_kobo)}
        posted=set(PaystackRenewalInvoiceM01.objects.filter(renewal=row,state='posted',invoice_code__in=codes).values_list('invoice_code',flat=True))
        if codes!=posted or PaystackRenewalInvoiceM01.objects.filter(renewal=row).exclude(state='posted').exists():state='cancel_requested'
    if row.state in ('cancel_requested','cancel_review') and state=='active':state='cancel_review'
    if price_drift:
        from .commerce_recovery_cases_m01 import observe
        observe('paystack','agreement_price_drift',row.provider_code)
    with transaction.atomic():
        current=CommerceRenewalM01.objects.select_for_update().get(pk=row.pk)
        if current.checked_at!=row.checked_at or CommerceRenewalM01.objects.filter(user=user,pk__gt=row.pk).exists():raise ValueError('Concurrent renewal change')
        current.state=state;current.save(update_fields=['state','checked_at'])
    return current


def cancel(user):
    if not configured() or not student(user):raise ValueError('Recurring billing unavailable')
    with transaction.atomic():
        row=CommerceRenewalM01.objects.select_for_update().get(user=user,receipt__sandbox=False,state__in=['active','review'])
        provider_code=code(row.provider_code,'SUB');row.state='cancelling';row.save(update_fields=['state','checked_at'])
    try:
        data=commerce_call('GET','/subscription/'+provider_code)
        verify_agreement_identity(row,data,amount_kobo=None)
        token=data.get('email_token')
        if not isinstance(token,str) or not token:raise ValueError('Missing cancellation token')
        commerce_call('POST','/subscription/disable',{'code':provider_code,'token':token},allow_empty=True)
        row.state='cancel_requested';row.save(update_fields=['state','checked_at'])
    except Exception:
        row.state='cancel_review';row.save(update_fields=['state','checked_at']);raise
    return row


@transaction.atomic
def enqueue_lifecycle_hint(event,data):
    """Authenticated, durable hint only; no direct transition, debit or entitlement.

    Accelerate the existing bounded agreement readback. Exact duplicate hints
    do not reschedule work or flood recovery cases.
    """
    if not configured():return False
    parsed=lifecycle_signal(event,data)
    if parsed is None:return False
    sub,invoice,amount=parsed
    row=CommerceRenewalM01.objects.select_for_update().filter(provider_code=sub,receipt__sandbox=False).first()
    if row is None:return False
    from cwic.models import DomainEvent
    from .commerce_recovery_cases_m01 import observe
    payload={'renewal':row.pk,'subscription':sub,'event':event,'invoice':invoice,'amount_kobo':amount}
    key='paystack-lifecycle-r351:'+hashlib.sha256(f'{event}:{sub}:{invoice or ""}'.encode()).hexdigest()
    entry,created=DomainEvent.objects.get_or_create(key=key,defaults={'kind':'finance.paystack_lifecycle_hint_r351','payload':payload})
    if entry.kind!='finance.paystack_lifecycle_hint_r351' or entry.payload!=payload:raise ValueError('Lifecycle hint identity conflict')
    if not created:return True
    if amount is not None and row.plan_amount_verified and amount!=row.plan_amount_kobo:
        observe('paystack','invoice_amount_conflict',invoice);return True
    if event=='invoice.payment_failed':observe('paystack','renewal_charge_failed',invoice)
    if row.state not in ('creating','cancelling'):
        CommerceRenewalM01.objects.filter(pk=row.pk).update(checked_at=timezone.now()-timedelta(hours=6))
    return True


def enqueue_verified_signal(data):
    """Called only after the existing webhook HMAC verification. Store no card data."""
    if not configured():return False
    sub_data=data.get('subscription') if isinstance(data,dict) else None
    sub_code=sub_data.get('subscription_code') if isinstance(sub_data,dict) else None
    renewal=CommerceRenewalM01.objects.filter(provider_code=sub_code,receipt__sandbox=False).first()
    if renewal is None:
        from .commerce_recovery_cases_m01 import observe
        observe('paystack','unmatched_invoice',str(sub_code or 'unknown'))
        return False
    # HMAC was validated by the caller. The signed signal is not payment
    # evidence; persist its identities before a provider outage can lose it.
    # post_invoice independently verifies frozen cohort amount, subscription,
    # invoice and transaction before any entitlement or money is posted.
    amount=data.get('amount')
    if type(amount) is not int or amount<=0 or amount%100:raise ValueError('Invalid signed invoice amount')
    invoice,sub,ref=invoice_signal(data,amount)
    try:
        with transaction.atomic():
            row,_=PaystackRenewalInvoiceM01.objects.get_or_create(invoice_code=invoice,defaults={'renewal':renewal,'transaction_reference':ref,'due_at':timezone.now()})
    except IntegrityError as exc:
        raise ValueError('Invoice transaction identity conflict') from exc
    if row.renewal_id!=renewal.pk or row.transaction_reference!=ref:raise ValueError('Invoice identity conflict')
    return True


def _verify_posted_invoice(row):
    from .payment_guard034 import is_opay_reference
    from cwic.models import JournalLine
    payment=row.payment
    if (not payment or not row.provider_paid_at or not payment.verified or not payment.verified_at
            or payment.user_id!=row.renewal.user_id or payment.plan!='monthly'
            or payment.external_reference!=row.transaction_reference or is_opay_reference(row.transaction_reference)
            or not payment.service_starts_at or not payment.service_ends_at
            or payment.service_starts_at>=payment.service_ends_at):
        raise ValueError('Posted renewal payment identity conflict')
    receipt=CommerceReceiptM01.objects.filter(payment=payment,provider='paystack',sandbox=False).first()
    gross=payment.amount_ngn*100
    if (not receipt or receipt.reference!=row.transaction_reference or receipt.user_id!=payment.user_id
            or receipt.amount_kobo!=gross or gross<=0 or receipt.expires_at!=payment.service_ends_at
            or sorted(JournalLine.objects.filter(entry__reference=f'receipt:{payment.pk}').values_list('account','debit_kobo','credit_kobo'))
                !=[('deferred_revenue',0,gross),('provider_clearing',gross,0)]):
        raise ValueError('Posted renewal receipt or journal conflict')
    return 'posted'


def post_invoice(pk):
    if not configured():raise ValueError('Live recurring disabled')
    row=PaystackRenewalInvoiceM01.objects.select_related('renewal__user','renewal__receipt').get(pk=pk)
    if row.state=='posted':return _verify_posted_invoice(row)
    renewal=row.renewal
    if renewal.receipt.sandbox or not renewal.receipt.expires_at:raise ValueError('Invalid renewal anchor')
    info=commerce_call('GET','/subscription/'+code(renewal.provider_code,'SUB'))
    verify_renewal_subscription_snapshot(renewal,info)
    if not renewal.plan_amount_verified:
        raise ValueError('Verified provider renewal amount required')
    data=verify(row.transaction_reference)
    plan_amount=renewal.plan_amount_kobo
    paid=renewal_evidence(info,data,invoice=row.invoice_code,subscription_code=renewal.provider_code,ref=row.transaction_reference,email=renewal.user.email,plan=agreement_plan(renewal),now=timezone.now(),earliest=renewal.receipt.expires_at,amount_kobo=plan_amount)
    with transaction.atomic():
        CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
        # Existing payment/Trust service locks payment then account. Lock any existing
        # matching payment first to maintain that ordering.
        payment=SubscriptionPayment.objects.select_for_update().filter(external_reference=row.transaction_reference).first()
        user=type(renewal.user).objects.select_for_update().get(pk=renewal.user_id)
        current=PaystackRenewalInvoiceM01.objects.select_for_update().get(pk=pk)
        if current.state=='posted':return _verify_posted_invoice(current)
        locked_renewal=CommerceRenewalM01.objects.select_for_update().get(pk=current.renewal_id)
        if locked_renewal.pk!=renewal.pk or not locked_renewal.plan_amount_verified or locked_renewal.plan_amount_kobo!=plan_amount or locked_renewal.provider_code!=renewal.provider_code or locked_renewal.state!=renewal.state:
            raise ValueError('Renewal agreement changed during posting')
        if (current.transaction_reference!=row.transaction_reference or current.invoice_code!=row.invoice_code
                or locked_renewal.user_id!=renewal.user_id or locked_renewal.receipt_id!=renewal.receipt_id
                or locked_renewal.receipt.expires_at!=renewal.receipt.expires_at or locked_renewal.receipt.sandbox
                or user.email!=renewal.user.email or not student(user) or user.has_complimentary_access):raise ValueError('Renewal account requires review')
        if competing_subscription(user,provider='paystack',own_renewal_id=renewal.pk):raise ValueError('Conflicting provider purchase')
        if PaystackRenewalInvoiceM01.objects.filter(renewal=renewal,state='posted',provider_paid_at__gte=paid).exclude(pk=pk).exists():raise ValueError('Out-of-order renewal; review required')
        if payment is not None:raise ValueError('Transaction already belongs to a payment; reconcile')
        from .models import CommercialPromotionRedemptionM15
        if CommercialPromotionRedemptionM15.objects.filter(reference=row.transaction_reference).exists():raise ValueError('Renewal reference belongs to a promotion; review required')
        from .provider_recovery_rules_m01 import renewal_can_post
        last=PaystackRenewalInvoiceM01.objects.filter(renewal=renewal,state='posted').select_related('payment').order_by('-provider_paid_at').first()
        anchor=last.payment.service_ends_at if last and last.payment_id else locked_renewal.receipt.expires_at
        anchor_payment_id=last.payment_id if last else locked_renewal.receipt.payment_id
        from cwic.models import PaymentReversal055k
        # The existing business lock serializes final refunds with renewal posting.
        # Never extend from a refunded/ambiguous anchor; retain the paid invoice for review.
        if not anchor_payment_id or PaymentReversal055k.objects.filter(payment_id=anchor_payment_id).exists():
            raise ValueError('Renewal anchor has unresolved refund or missing payment evidence; review required')
        from .commerce_closure_rules_m01 import contiguous_invoice
        if not contiguous_invoice(paid=paid,earliest=renewal.receipt.expires_at,now=timezone.now(),paid_until=user.paid_until,previous_end=anchor):raise ValueError('Non-contiguous invoice requires review; no new charge')
        payment=SubscriptionPayment.objects.create(user=user,plan='monthly',external_reference=row.transaction_reference,amount_ngn=plan_amount//100,quoted_amount_ngn=plan_amount//100,pricing_basis='standard')
        from .commerce_m01 import settle_live_checkout
        payment=settle_live_checkout(payment,'paystack',paystack_data=data,renewal_anchor=anchor,renewal_invoice_id=current.pk)
        current.payment=payment;current.provider_paid_at=paid;current.state='posted';current.save(update_fields=['payment','provider_paid_at','state','updated_at'])
    return 'posted'


def process(limit=10):
    if not configured() or type(limit) is not int or not 1<=limit<=30:raise ValueError('Invalid worker configuration')
    now=timezone.now();counts=Counter()
    due=Q(state='pending',due_at__lte=now)|Q(state='running',due_at__lte=now)
    PaystackRenewalInvoiceM01.objects.filter(due,attempts__gte=8).update(state='review',updated_at=now)
    for pk in list(PaystackRenewalInvoiceM01.objects.filter(due,attempts__lt=8).order_by('due_at','pk').values_list('pk',flat=True)[:limit]):
        from .worker_run056y import checkpoint
        checkpoint()
        now=timezone.now()
        if not PaystackRenewalInvoiceM01.objects.filter(pk=pk).filter(Q(state='pending',due_at__lte=now)|Q(state='running',due_at__lte=now),attempts__lt=8).update(state='running',due_at=now+timedelta(minutes=10),attempts=F('attempts')+1,updated_at=now):continue
        row=PaystackRenewalInvoiceM01.objects.get(pk=pk)
        try:state=post_invoice(pk)
        except PaystackUnavailable:state='pending' if row.attempts<8 else 'review'
        except (ValueError,KeyError,TypeError):
            from .commerce_recovery_cases_m01 import observe
            observe('paystack','invoice_review',row.invoice_code,reference=row.transaction_reference)
            state='review'
        if state!='posted':PaystackRenewalInvoiceM01.objects.filter(pk=pk,state='running',attempts=row.attempts).update(state=state,due_at=timezone.now()+timedelta(minutes=min(120,2**row.attempts)),updated_at=timezone.now())
        counts[state]+=1
    return dict(counts)
