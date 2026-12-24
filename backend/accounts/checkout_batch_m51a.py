"""Existing checkout readback task, shared bounded budget across providers.

Only existing reservations are reconciled. Sandbox evidence never posts money;
production OPay retains its hard contract and release gates. Live commercial and
sponsor readback still require their existing actor/callback authorization.
"""
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Q
from django.utils import timezone
from .models import CommerceReceiptM01
from .checkout_batch_rules_m51a import Candidate, execute_candidates
from .payment_guard034 import OPAY_REFERENCE
from . import opay_checkout_m51a as sandbox, opay_live_m51a as live
from .opay_contract_m51a import OPayContractError
from .checkout_reconcile_m01 import reconcile_one, due_quotes
from .commerce_recovery_cases_m01 import observe

INTERVAL = timedelta(minutes=5)


def _sandbox_account():
    from uuid import UUID
    account = getattr(settings,'CW_COMMERCE_SANDBOX_ACCOUNT','')
    try:
        return account if isinstance(account,str) and str(UUID(account))==account else None
    except ValueError:
        return None


def _sandbox_ready():
    return bool(_sandbox_account() and sandbox.sandbox_configured())


def _paystack_due(cutoff, limit):
    from django.db.models.functions import Coalesce
    # A fresh, never-read Paystack quote must not permanently outrank older OPay work.
    rows = due_quotes(cutoff).annotate(batch_readback_at=Coalesce('checkout_checked_at','created_at')).order_by('batch_readback_at','pk').values_list('pk','batch_readback_at')[:limit]
    return [Candidate('paystack',pk,stamp) for pk,stamp in rows]


def _opay_due(cutoff, limit, *, test):
    rows = CommerceReceiptM01.objects.filter(provider='opay',sandbox=test,state__in=('initial','pending'),checked_at__lte=cutoff).filter(
        Q(payment__isnull=True)|Q(payment__checkout_checked_at__isnull=True)|Q(payment__checkout_checked_at__lte=cutoff))
    if test:
        account = _sandbox_account()
        if not account:return []
        rows = rows.filter(user_id=account,user__is_active=True,user__email_verified=True,user__is_staff=False,user__is_superuser=False)
    else:
        rows = rows.filter(payment__isnull=False)
    return [Candidate('opay_sandbox' if test else 'opay_live',pk,stamp,ref,user)
            for pk,stamp,ref,user in rows.order_by('checked_at','pk').values_list('pk','checked_at','reference','user_id')[:limit]]


def _opay_readback(row, *, test):
    if row.route != ('opay_sandbox' if test else 'opay_live'):
        raise ValueError('Cross-provider recovery route')
    # Re-resolve exact current receipt before the adapter; adapter repeats this
    # under its account/reservation lock. No terminal or foreign receipt is retried.
    current = CommerceReceiptM01.objects.filter(pk=row.pk,provider='opay',sandbox=test,
        reference=row.reference,user_id=row.user_id,state__in=('initial','pending'),checked_at=row.checked_at).exists()
    if not current:return 'superseded'
    if not test and not live.scheduled_readback_allowed():return 'provider_unavailable'
    if test and not _sandbox_ready():return 'provider_unavailable'
    try:
        if not OPAY_REFERENCE.fullmatch(row.reference):raise OPayContractError('Invalid reservation')
        result = (sandbox if test else live).reconcile(row.reference,user_id=row.user_id,scheduled_receipt_id=row.pk)
    except (ValueError,ObjectDoesNotExist):
        # Uncertain response or identity: retain hold and expose a redacted owner
        # case. CAS cooldown is scheduling metadata only; never clear a hold or
        # change a payment, receipt state, order, amount, ledger or entitlement.
        CommerceReceiptM01.objects.filter(pk=row.pk,provider='opay',sandbox=test,
            reference=row.reference,user_id=row.user_id,state__in=('initial','pending'),checked_at=row.checked_at).update(checked_at=timezone.now())
        observe('opay','checkout_readback_unresolved',f'{row.route}:{row.pk}',reference=row.reference if OPAY_REFERENCE.fullmatch(row.reference) else '')
        return 'readback_unresolved'
    if result=='review':
        observe('opay','checkout_readback_review',f'{row.route}:{row.pk}',reference=row.reference)
    return 'sandbox_verified' if test and result=='verified' else result


def reconcile_checkouts(*, limit=20, paystack=False, opay=False):
    if type(limit) is not int or not 1<=limit<=50 or type(paystack) is not bool or type(opay) is not bool or not (paystack or opay):
        raise ValueError('Explicit provider selection and limit 1–50 required')
    from .worker_run056y import checkpoint
    cutoff=timezone.now()-INTERVAL; rows=[]; unavailable=[]
    if paystack:
        if getattr(settings,'PAYSTACK_SECRET_KEY',''):rows.extend(_paystack_due(cutoff,limit))
        else:unavailable.append('paystack')
    if opay:
        if _sandbox_ready():rows.extend(_opay_due(cutoff,limit,test=True))
        elif live.scheduled_readback_allowed():rows.extend(_opay_due(cutoff,limit,test=False))
        else:unavailable.append('opay')
    report=execute_candidates(rows,limit,handlers={
        'paystack':lambda r:reconcile_one(r.pk),
        'opay_sandbox':lambda r:_opay_readback(r,test=True),
        'opay_live':lambda r:_opay_readback(r,test=False)},checkpoint=checkpoint)
    if unavailable:report['unavailable']=unavailable
    return report
