"""Provider evidence and sandbox isolation. No automatic payouts or live Play activation."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from .models import (CommerceReceiptM01, CommerceRenewalM01, StudentCommissionM01,
                     StudentReferralAttribution, ReferralAttribution, SubscriptionPayment, CampusBusinessSettings)
from .commerce_rules_m01 import reward_kobo, valid_plan, REWARDS
from .payment_guard034 import receipt_matches, require_checkout_witness
from .subscription_service import _add_months


def sandbox_allowed(user):
    return bool(settings.DEBUG and getattr(settings,'CW_COMMERCE_SANDBOX',False)
        and str(user.pk)==getattr(settings,'CW_COMMERCE_SANDBOX_ACCOUNT','')
        and user.is_active and user.email_verified and not user.is_staff)


def paystack_mode():
    key=getattr(settings,'PAYSTACK_SECRET_KEY','')
    if key.startswith('sk_test_'): return 'test'
    if key.startswith('sk_live_'): return 'live'
    return 'unconfigured'


@transaction.atomic
def claim_paystack_identity(*, domain, provider_id, reference, amount_kobo, account):
    """Caller owns the settlement transaction; shared existing outbox uniqueness.
    Historical subscription IDs were not retained; no invented retrospective claim.
    """
    if (domain not in ('live','test') or type(provider_id) is not int or not 0 < provider_id < 10**30
            or not isinstance(reference,str) or not 1 <= len(reference) <= 120
            or type(amount_kobo) is not int or amount_kobo <= 0 or not account):
        raise ValueError('Invalid provider transaction identity')
    from cwic.models import DomainEvent
    from cwic.services import record_event
    if domain == 'live':
        from django.db.models import Q
        historical=DomainEvent.objects.filter(kind='finance.campaign_checkout_verified_r66').filter(Q(payload__provider_id=provider_id)|Q(payload__reference=reference))
        if historical.exclude(payload__reference=reference,payload__provider_id=provider_id,payload__gross_kobo=amount_kobo).exists():
            raise ValueError('Provider transaction already allocated to a conflicting campaign')
    import hashlib
    payload={'reference':reference,'provider_id':provider_id,'amount_kobo':amount_kobo,'account':str(account)}
    row=record_event(key=f'paystack-transaction:{domain}:{provider_id}',kind='finance.paystack_transaction_identity_m45a',payload=payload)
    record_event(key=f'paystack-reference:{domain}:'+hashlib.sha256(reference.encode()).hexdigest(),kind='finance.paystack_transaction_identity_m45a',payload=payload)
    return row


@transaction.atomic
def locked_checkout(payment_id, expected):
    # Callers also hold an outer transaction through activation and receipt posting.
    payment=SubscriptionPayment.objects.select_for_update().select_related('user').get(pk=payment_id)
    require_checkout_witness(payment,expected)
    return payment


def record_sandbox_outcome(row, state):
    """Shared local test receipt transition; caller holds reservation locks.

    This cannot mark a payment financially verified, post journal entries,
    fund a commercial invoice or extend actual access. A receipt's first
    verified subscription expiry is immutable on replay.
    """
    if (not row.sandbox or row.provider not in ('opay','paystack')
            or state not in ('verified','pending','review')
            or (row.state=='review' and state!='review')
            or (row.state=='verified' and state=='pending')):
        raise ValueError('Invalid sandbox receipt transition')
    payment=row.payment if row.payment_id else None
    if payment is None and row.provider!='opay':raise ValueError('Payment required')
    if payment is not None and (payment.verified or payment.user_id!=row.user_id
            or payment.external_reference!=row.reference or payment.amount_ngn*100!=row.amount_kobo):
        raise ValueError('Sandbox payment identity conflict')
    fields=['state','checked_at']
    if state=='verified' and payment is not None and row.expires_at is None:
        row.expires_at=_add_months(timezone.now(),1);fields.append('expires_at')
    row.state=state;row.save(update_fields=fields)
    if payment is not None:
        payment.checkout_resolution={'verified':'settled','pending':'unresolved','review':'review'}[state]
        payment.save(update_fields=['checkout_resolution'])
    return row


@transaction.atomic
def record_paystack(payment, data):
    payment=SubscriptionPayment.objects.select_for_update().select_related('user').get(pk=payment.pk)
    from .payment_guard034 import is_opay_reference
    if is_opay_reference(payment.external_reference):raise ValueError("OPay reference cannot settle through Paystack")
    if not receipt_matches(data,payment.external_reference,payment.amount_ngn*100,payment.user.email):
        raise ValueError('Payment mismatch')
    domain=data.get('domain'); mode=paystack_mode()
    if domain != mode or domain not in ('test','live') or type(data.get('id')) is not int or data['id']<=0:
        raise ValueError('Provider environment mismatch')
    sandbox=domain=='test'
    if sandbox and not sandbox_allowed(payment.user): raise ValueError('Sandbox account required')
    if sandbox:
        # Serialize the sandbox receipt decision with the account-bound OPay
        # reservation. Preserve exact Paystack receipt replays, but do not
        # silently accept a second sandbox provider's late success.
        user=get_user_model().objects.select_for_update().get(pk=payment.user_id)
        existing=CommerceReceiptM01.objects.filter(provider='paystack',reference=payment.external_reference,
            payment=payment,user=user,sandbox=True,amount_kobo=payment.amount_ngn*100).exists()
        if not existing and CommerceReceiptM01.objects.filter(user=user,provider='opay',sandbox=True,payment__isnull=False).exists():
            raise ValueError('Conflicting OPay sandbox receipt; payment requires review')
        from .opay_checkout_m51a import pending as opay_pending
        if not existing and opay_pending(user):
            raise ValueError('Conflicting OPay reservation; payment requires review')
    if not sandbox and not payment.verified: raise ValueError('Live activation must use existing verified payment service')
    claim_paystack_identity(domain=domain,provider_id=data['id'],reference=payment.external_reference,
                            amount_kobo=payment.amount_ngn*100,account=payment.user_id)
    if not sandbox:
        return finalize_live_receipt(payment, 'paystack')
    expiry=_add_months(timezone.now(),1)
    row,created=CommerceReceiptM01.objects.get_or_create(provider='paystack',reference=payment.external_reference,defaults={
        'user':payment.user,'payment':payment,'sandbox':sandbox,'amount_kobo':payment.amount_ngn*100,'expires_at':expiry})
    if (row.user_id!=payment.user_id or row.sandbox!=sandbox or row.payment_id!=payment.pk
            or row.amount_kobo!=payment.amount_ngn*100):
        raise ValueError('Receipt ownership, payment binding or amount conflict')
    # Never alter real paid_until, SubscriptionPayment.verified, or existing financial journals.
    record_sandbox_outcome(row,'verified')
    return row


@transaction.atomic
def finalize_live_receipt(payment, provider):
    """Existing shared financial consumers; caller owns verified settlement transaction.

    Provider identity must already be independently established. OPay requires a
    live, order-bound proof; a sandbox receipt or a caller boolean is insufficient.
    """
    from .payment_guard034 import is_opay_reference
    payment=SubscriptionPayment.objects.select_for_update().get(pk=payment.pk)
    if not payment.verified or not payment.verified_at or provider not in ('paystack','opay'):
        raise ValueError('Verified live payment required')
    if provider=='opay':
        from .opay_live_m51a import require_live_evidence
        require_live_evidence(payment)
    elif is_opay_reference(payment.external_reference):
        raise ValueError('Provider mismatch')
    else:
        import hashlib
        from cwic.models import DomainEvent
        kind='finance.paystack_transaction_identity_m45a'
        claim=DomainEvent.objects.filter(key='paystack-reference:live:'+hashlib.sha256(payment.external_reference.encode()).hexdigest(),kind=kind).first()
        if claim is None or not isinstance(claim.payload,dict):raise ValueError('Live Paystack claim missing')
        provider_id=claim.payload.get('provider_id')
        expected={'reference':payment.external_reference,'provider_id':provider_id,'amount_kobo':payment.amount_ngn*100,'account':str(payment.user_id)}
        if type(provider_id) is not int or provider_id<=0 or claim.payload!=expected or not DomainEvent.objects.filter(key=f'paystack-transaction:live:{provider_id}',kind=kind,payload=expected).exists():
            raise ValueError('Live Paystack claim mismatch')
    row,created=CommerceReceiptM01.objects.get_or_create(provider=provider,reference=payment.external_reference,defaults={
        'user_id':payment.user_id,'payment':payment,'sandbox':False,'amount_kobo':payment.amount_ngn*100,'expires_at':payment.service_ends_at})
    if (row.user_id!=payment.user_id or row.sandbox or row.payment_id!=payment.pk
            or row.amount_kobo!=payment.amount_ngn*100 or row.state not in ('pending','verified')):
        raise ValueError('Live receipt identity or state conflict')
    first=created or row.state=='pending'
    if row.state=='pending':
        row.state='verified';row.expires_at=payment.service_ends_at;row.save(update_fields=['state','expires_at','checked_at'])
    if first:accrue_commission(row)
    from .promotions_m15 import settle_payment
    try:settle_payment(payment,row)
    except Exception as exc:
        from .business_m09 import audit
        from .models import CommercialPromotionRedemptionM15
        CommercialPromotionRedemptionM15.objects.filter(reference=payment.external_reference,state='reserved').update(state='review')
        audit('promotion_settlement_review',{'payment':payment.pk,'error_class':type(exc).__name__})
    return row


@transaction.atomic
def settle_live_checkout(payment, provider, *, paystack_data=None, renewal_anchor=None, renewal_invoice_id=None):
    """Atomic shared entitlement, journal, receipt and commission orchestration.

    Paystack receipts and direct OPay order proofs enter through distinct validation.
    No arbitrary provider string or sandbox state can authorize production posting.
    """
    from .subscription_service import verify_recorded_payment
    from .payment_guard034 import is_opay_reference
    payment=SubscriptionPayment.objects.select_for_update().select_related('user').get(pk=payment.pk)
    if provider=='paystack':
        if paystack_mode()!='live' or not receipt_matches(paystack_data,payment.external_reference,payment.amount_ngn*100,payment.user.email) or paystack_data.get('domain')!='live':
            raise ValueError('Independent live Paystack receipt required')
        claim_paystack_identity(domain='live',provider_id=paystack_data.get('id'),reference=payment.external_reference,amount_kobo=payment.amount_ngn*100,account=payment.user_id)
    elif provider=='opay':
        if not is_opay_reference(payment.external_reference) or paystack_data is not None or renewal_anchor is not None or renewal_invoice_id is not None:
            raise ValueError('Invalid OPay settlement invocation')
        from .opay_live_m51a import require_live_evidence
        require_live_evidence(payment)
    else:raise ValueError('Unsupported payment provider')
    activated=verify_recorded_payment(payment.pk,provider_confirmed=True,renewal_anchor=renewal_anchor,renewal_invoice_id=renewal_invoice_id)
    finalize_live_receipt(activated,provider)
    return activated


@transaction.atomic
def accrue_commission(receipt):
    # Direct reconciliation callers must not use a stale or foreign receipt.
    if receipt.payment_id is None:return
    payment=SubscriptionPayment.objects.select_for_update().get(pk=receipt.payment_id)
    user=get_user_model().objects.select_for_update().get(pk=payment.user_id)
    receipt=CommerceReceiptM01.objects.select_for_update().get(pk=receipt.pk)
    if (receipt.sandbox or receipt.provider not in ('paystack','opay') or receipt.state!='verified'
            or receipt.payment_id!=payment.pk or receipt.user_id!=user.pk or not payment.verified
            or payment.plan!='monthly' or receipt.amount_kobo!=payment.amount_ngn*100
            or receipt.reference!=payment.external_reference):return
    if receipt.provider=='opay':
        from .opay_live_m51a import require_live_evidence
        require_live_evidence(payment)
    from cwic.models import PaymentReversal055k
    if PaymentReversal055k.objects.filter(payment=payment).exists():
        from .business_m09 import audit
        audit('personal_commission_refund_review',{'receipt':receipt.pk});return
    mode=getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled')
    if mode not in ('all','plus'):return
    attribution=StudentReferralAttribution.objects.select_related('referrer').filter(user=user).first()
    if not attribution or attribution.referrer_id==user.pk:return
    ref=attribution.referrer
    eligible=ref.is_active and ref.email_verified and not ref.is_staff and not user.has_complimentary_access
    from .personal_policy_m13 import binding_for,accrue,legacy_student_reward_allowed
    binding=binding_for(user.pk)
    from .paid_referrer_r64 import qualifying_referrer
    eligible=eligible and qualifying_referrer(ref,binding,mode)
    if binding:
        if eligible and not ref.is_superuser and not ReferralAttribution.objects.filter(user=user).exists():
            try:accrue(binding,receipt)
            except ValueError:
                from .business_m09 import audit
                audit('personal_commission_review_required',{'binding':binding.pk,'receipt':receipt.pk})
        return
    if not legacy_student_reward_allowed(attribution):
        from .business_m09 import audit
        audit('legacy_commission_binding_review',{'attribution':attribution.pk})
        return
    from django.db.models import Q
    # Stable paid-period order, not the count at the time delayed evidence arrives.
    paid_at=receipt.payment.verified_at
    if paid_at is None:return
    period=SubscriptionPayment.objects.filter(user=user,verified=True,plan='monthly').filter(Q(verified_at__lt=paid_at)|Q(verified_at=paid_at,pk__lte=receipt.payment_id)).count()
    from .models import GoogleOrderM01
    store=GoogleOrderM01.objects.filter(purchase__receipt__user=user,purchase__receipt__sandbox=False,state__in=['PROCESSED','PARTIALLY_REFUNDED','REFUNDED','PENDING_REFUND'])
    if store.exists():
        if not receipt.payment.service_starts_at or not receipt.payment.service_ends_at or store.filter(service_start__lt=receipt.payment.service_ends_at,service_end__gt=receipt.payment.service_starts_at).exists():return
        period+=store.filter(service_end__lte=receipt.payment.service_starts_at).count()
    amount=reward_kobo(period,receipt.amount_kobo,live=True,eligible=eligible,partner=ReferralAttribution.objects.filter(user=user).exists())
    if amount:
        from .personal_policy_m13 import accrue_legacy
        accrue_legacy(receipt,ref,period,amount)


def start_test_renewal(user, reference, consent_amount_kobo=None):
    """Explicit browser consent only. Reserve before remote write; never retry ambiguity."""
    from .paystack_service import verify, commerce_call
    if not sandbox_allowed(user) or paystack_mode()!='test':raise ValueError('Test renewal is disabled')
    receipt=CommerceReceiptM01.objects.filter(user=user,provider='paystack',reference=reference,sandbox=True,state='verified').first()
    if receipt is None or not receipt.expires_at or receipt.expires_at<=timezone.now():raise ValueError('Verified active test receipt required')
    plan=getattr(settings,'CW_PAYSTACK_MONTHLY_TEST_PLAN','')
    import re
    if not re.fullmatch(r'PLN_[A-Za-z0-9]+',plan):raise ValueError('Configure test monthly plan')
    from .business_m09 import current
    from .provider_prices_m10 import checkout_allowed
    version,policy=current()
    local=CampusBusinessSettings.current()
    expected_amount=policy['monthly_price_kobo']
    if not checkout_allowed('paystack',expected_amount,policy_snapshot=(version,policy),local=local):raise ValueError('Test renewal policy or local price is not ready')
    if type(consent_amount_kobo) is not int or consent_amount_kobo!=expected_amount:raise ValueError('Test renewal consent price changed')
    if not valid_plan(commerce_call('GET','/plan/'+plan),code=plan,amount=expected_amount):raise ValueError('Plan does not match the current monthly price')
    data=verify(reference); auth=data.get('authorization') or {}; customer=data.get('customer') or {}
    if data.get('domain')!='test' or not receipt_matches(data,reference,receipt.amount_kobo,user.email) or auth.get('reusable') is not True or auth.get('channel')!='card':raise ValueError('Reusable verified test card required')
    if not re.fullmatch(r'AUTH_[A-Za-z0-9]+',str(auth.get('authorization_code',''))) or not re.fullmatch(r'CUS_[A-Za-z0-9]+',str(customer.get('customer_code',''))):raise ValueError('Invalid provider authorization')
    with transaction.atomic():
        local=CampusBusinessSettings.objects.select_for_update().get(pk=1)
        active,policy_now=current()
        if (getattr(active,'pk',None)!=getattr(version,'pk',None) or policy_now!=policy or not checkout_allowed('paystack',expected_amount,policy_snapshot=(active,policy_now),local=local)):
            raise ValueError('Test renewal consent or policy changed')
        user=get_user_model().objects.select_for_update().get(pk=user.pk)
        from .commercial_m01 import competing_subscription, pending_checkout
        if competing_subscription(user,provider='paystack') or pending_checkout(user):raise ValueError('Resolve existing checkout or subscription first')
        row,created=CommerceRenewalM01.objects.get_or_create(user=user,receipt__sandbox=True,defaults={'receipt':receipt,'plan_amount_kobo':expected_amount,'plan_amount_verified':True})
        if not created:raise ValueError('Existing renewal reservation; reconcile before retry')
    try:
        result=commerce_call('POST','/subscription',{'customer':customer['customer_code'],'authorization':auth['authorization_code'],'plan':plan,'start_date':receipt.expires_at.isoformat()})
        code=result.get('subscription_code','')
        if not re.fullmatch(r'SUB_[A-Za-z0-9]+',code):raise ValueError('Unknown subscription result')
        row.provider_code=code;row.state='active';row.save(update_fields=['provider_code','state','checked_at'])
    except Exception:
        row.state='review';row.save(update_fields=['state','checked_at']);raise
    return row


def cancel_test_renewal(user):
    from .paystack_service import commerce_call
    if not sandbox_allowed(user) or paystack_mode()!='test':raise ValueError('Test renewal is disabled')
    with transaction.atomic():
        row=CommerceRenewalM01.objects.select_for_update().get(user=user,receipt__sandbox=True,state='active')
        row.state='cancelling';row.save(update_fields=['state','checked_at'])
    try:
        data=commerce_call('GET','/subscription/'+row.provider_code)
        if data.get('subscription_code')!=row.provider_code or (data.get('customer') or {}).get('email','').casefold()!=user.email.casefold():raise ValueError('Subscription ownership mismatch')
        token=data.get('email_token')
        if not isinstance(token,str) or not token:raise ValueError('Missing cancellation token')
        commerce_call('POST','/subscription/disable',{'code':row.provider_code,'token':token},allow_empty=True)
        row.state='cancel_requested';row.save(update_fields=['state','checked_at'])
    except Exception:
        row.state='review';row.save(update_fields=['state','checked_at']);raise
    return row


def refresh_test_renewal(user):
    """Read provider state; never creates a new subscription or makes a charge."""
    from .paystack_service import commerce_call
    if not sandbox_allowed(user) or paystack_mode()!='test':raise ValueError('Test renewal is disabled')
    row=CommerceRenewalM01.objects.filter(user=user,receipt__sandbox=True).order_by('-pk').first()
    if row is None:raise CommerceRenewalM01.DoesNotExist()
    if not row.provider_code:raise ValueError('Ambiguous creation requires provider review')
    data=commerce_call('GET','/subscription/'+row.provider_code)
    if data.get('subscription_code')!=row.provider_code or (data.get('customer') or {}).get('email','').casefold()!=user.email.casefold():raise ValueError('Subscription ownership mismatch')
    state=data.get('status')
    mapping={'active':'active','non-renewing':'cancel_requested','cancelled':'cancelled','complete':'cancelled','completed':'cancelled','attention':'review'}
    if state not in mapping:raise ValueError('Unknown provider renewal state')
    with transaction.atomic():
        current=CommerceRenewalM01.objects.select_for_update().get(pk=row.pk)
        if current.checked_at!=row.checked_at:raise ValueError('Concurrent renewal change; refresh again')
        current.state=mapping[state];current.save(update_fields=['state','checked_at'])
    return current

def commission_status(row):
    """Read-only status derived from existing owner-reviewed bank evidence.
    Never report an available withdrawal merely because a provider confirmed payment.
    """
    from cwic.models import BankSettlementPayment,BankStatementLine,PaymentReversal055k
    if row.receipt.sandbox:return 'excluded'
    if row.receipt.provider=='google_order':
        from .models import GoogleSettlementAllocationM01,GoogleOrderM01
        order=GoogleOrderM01.objects.filter(order_id=row.receipt.reference,purchase__receipt__user_id=row.receipt.user_id,purchase__receipt__sandbox=False).first()
        if not order:return 'excluded'
        if order.refund_kobo:return 'partial_or_full_reversal'
        return 'settlement_matched_review' if GoogleSettlementAllocationM01.objects.filter(order=order).exists() else 'pending_settlement'
    if not row.receipt.payment_id:return 'excluded'
    if PaymentReversal055k.objects.filter(payment_id=row.receipt.payment_id).exists():return 'partial_or_full_reversal' 
    settlement=BankSettlementPayment.objects.filter(payment_id=row.receipt.payment_id).values_list('settlement_id',flat=True).first()
    if settlement:
        from cwic.models import BankSettlement
        from .mixed_paystack_r72 import bank_evidence
        from django.core.exceptions import ObjectDoesNotExist
        try:
            match=BankSettlement.objects.get(pk=settlement)
            if row.receipt.provider=='opay':
                from .opay_reward_wallet_m51a import inspect_wallet_part
                inspect_wallet_part(row,match,timezone.now())
            else:bank_evidence(match)
            return 'settlement_matched_review'
        except (ValueError,KeyError,TypeError,ObjectDoesNotExist):pass
    return 'pending_settlement'
