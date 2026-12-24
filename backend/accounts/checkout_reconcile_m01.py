"""Bounded reconciliation of existing Paystack quotes. Never initiates charges.
Verified historical records remain immutable. A delayed success still goes
through the existing locked settlement path; conflicting intro receipts require review.
"""
from collections import Counter
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .models import SubscriptionPayment
from .payment_guard034 import REFERENCE, checkout_witness, require_checkout_witness
from .paystack_service import verify, PaystackUnavailable
from .checkout_rules_m01 import classify_receipt
from .subscription_service import verify_recorded_payment

MIN_INTERVAL = timedelta(minutes=5)


def unresolved_quotes(user=None):
    q = SubscriptionPayment.objects.filter(verified=False, quoted_amount_ngn__isnull=False, external_reference__startswith='cw_').exclude(checkout_resolution__in=['retryable','settled'])
    return q if user is None else q.filter(user=user)


def reconcile_one(payment_id, *, user_id=None, provider=verify):
    now = timezone.now()
    with transaction.atomic():
        q = SubscriptionPayment.objects.select_for_update().filter(pk=payment_id)
        if user_id is not None:
            q = q.filter(user_id=user_id)
        row = q.first()
        if row is None:
            return 'not_found'
        from .payment_guard034 import is_opay_reference
        if is_opay_reference(row.external_reference):return 'review'
        if row.verified:
            return 'settled'
        if not REFERENCE.fullmatch(row.external_reference) or row.quoted_amount_ngn is None:
            return 'review'
        if row.checkout_checked_at and row.checkout_checked_at > now-MIN_INTERVAL:
            return 'throttled'
        row.checkout_checked_at = now
        row.save(update_fields=['checkout_checked_at'])
        expected=checkout_witness(row)
        ref, amount, email = row.external_reference, row.amount_ngn*100, row.user.email
    try:
        data = provider(ref)
    except PaystackUnavailable:
        return 'provider_unavailable'
    from .commerce_m01 import record_paystack,paystack_mode,locked_checkout,settle_live_checkout
    sandbox = paystack_mode()=='test' or (isinstance(data,dict) and data.get('domain')=='test')
    if sandbox:
        from .commerce_m01 import sandbox_allowed
        if paystack_mode()!='test' or not isinstance(data,dict) or data.get('domain')!='test' or not sandbox_allowed(row.user):
            verdict='review'
        else:
            verdict=classify_receipt(data,ref,amount,email,require_live=False)
            if verdict=='settled':
                try:
                    with transaction.atomic():
                        row=locked_checkout(payment_id,expected)
                        record_paystack(row,data)
                    return 'sandbox_verified'
                except ValueError:verdict='review'
    else:
        verdict=classify_receipt(data, ref, amount, email, require_live=(not settings.DEBUG or getattr(settings, 'CW_SUBSCRIPTION_PROVIDER_ONLY', False)))
    if verdict == 'settled':
        try:
            with transaction.atomic():
                row=locked_checkout(payment_id,expected)
                if classify_receipt(data,row.external_reference,row.amount_ngn*100,row.user.email,require_live=(not settings.DEBUG or getattr(settings,'CW_SUBSCRIPTION_PROVIDER_ONLY',False) or paystack_mode()=='live'))!='settled':
                    raise ValueError('Receipt no longer matches checkout')
                if paystack_mode()=='live':settle_live_checkout(row,'paystack',paystack_data=data)
                else:verify_recorded_payment(payment_id,provider_confirmed=True)
        except ValueError:
            from .commerce_recovery_cases_m01 import observe
            observe('paystack','verified_checkout_conflict',ref,reference=ref)
            verdict = 'review'
    with transaction.atomic():
        row = SubscriptionPayment.objects.select_for_update().get(pk=payment_id)
        if row.verified:
            return 'settled'
        if row.checkout_resolution=='settled':
            from .models import CommerceReceiptM01
            if CommerceReceiptM01.objects.filter(payment=row,user_id=row.user_id,provider='paystack',sandbox=True,reference=row.external_reference,amount_kobo=row.amount_ngn*100).exists():
                return 'sandbox_verified'
        if row.checkout_checked_at != now:
            return 'superseded'
        try:require_checkout_witness(row,expected)
        except ValueError:return 'superseded'
        row.checkout_resolution = verdict
        row.save(update_fields=['checkout_resolution'])
    return verdict


def due_quotes(cutoff):
    # Include failed references in periodic review: late success is never ignored.
    # Oldest checked first prevents one persistent pending receipt starving others.
    from django.db.models import F
    return SubscriptionPayment.objects.filter(verified=False,quoted_amount_ngn__isnull=False,external_reference__startswith='cw_').exclude(checkout_resolution='settled').filter(Q(checkout_checked_at__isnull=True)|Q(checkout_checked_at__lte=cutoff)).order_by(F('checkout_checked_at').asc(nulls_first=True),'pk')


def reconcile_pending(limit=20):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError('Limit must be 1–50')
    if not getattr(settings, 'PAYSTACK_SECRET_KEY', ''):
        raise ValueError('Paystack is not configured')
    rows=due_quotes(timezone.now()-MIN_INTERVAL).values_list('pk',flat=True)[:limit]
    counts=Counter()
    from .worker_run056y import checkpoint
    for pk in list(rows):
        checkpoint()
        counts[reconcile_one(pk)] += 1
    return {'checked':sum(counts.values()), 'outcomes':dict(counts)}
