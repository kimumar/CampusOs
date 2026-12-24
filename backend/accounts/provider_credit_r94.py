"""Reserve before optional network I/O; count even timeout/crash/unknown outcomes.
No paid requests, automatic rollover, or refund of a potentially consumed credit.
All application processes must use the same authoritative database.
"""
from .provider_credit_rules_r94 import valid_policy, window

class CreditDenied(ValueError):
    pass


def reserve(provider):
    from django.db import DatabaseError, transaction
    from django.db.models import F
    from django.utils import timezone
    from .models import ProviderCreditMonthR94, ProviderCreditDayR94
    from .infra_budget_r96 import current_budget, provider_evidence
    from .infra_reservation_r97 import lock_gate
    # Refuse an outer transaction: rollback after network I/O could restore
    # credits for a real request. Production callers reserve in autocommit.
    if not transaction.get_autocommit():
        raise CreditDenied('Provider reservation requires a committed transaction')
    try:
        with transaction.atomic(durable=True):
            lock_gate()
            now = timezone.now()
            month,day=window(now)
            if not current_budget(now)['admission_allowed']:
                raise CreditDenied('Infrastructure cost evidence unavailable or over cap')
            policy = ProviderCreditMonthR94.objects.select_for_update(of=('self',)).filter(provider=provider, month=month, enabled=True,
                approved_by__is_active=True, approved_by__is_staff=True, approved_by__is_superuser=True,
                approved_by__email_verified=True).first()
            if policy is None or not valid_policy(provider, policy.daily_limit, policy.monthly_limit, policy.evidence, policy.zero_charge):
                raise CreditDenied('No current verified zero-charge allowance')
            if not provider_evidence(policy, now):
                raise CreditDenied('Provider hard-cap or remaining-credit evidence unavailable')
            # Conditional write is atomic, including on SQLite. Concurrent
            # revocation/limit edits invalidate the snapshot, not the cap.
            updated = ProviderCreditMonthR94.objects.filter(pk=policy.pk, enabled=True, zero_charge=True,
                daily_limit=policy.daily_limit, monthly_limit=policy.monthly_limit, evidence=policy.evidence,
                approved_by_id=policy.approved_by_id, consumed__lt=policy.monthly_limit).update(consumed=F('consumed')+1)
            if updated != 1:
                raise CreditDenied('Monthly allowance unavailable')
            if window(timezone.now()) != (month,day) or not ProviderCreditMonthR94.objects.filter(pk=policy.pk,approved_by__is_active=True,approved_by__is_staff=True,approved_by__is_superuser=True,approved_by__email_verified=True).exists():
                raise CreditDenied('Allowance authorization or UTC window changed')
            row, _ = ProviderCreditDayR94.objects.get_or_create(month_id=policy.pk, day=day)
            if ProviderCreditDayR94.objects.filter(pk=row.pk, consumed__lt=policy.daily_limit).update(consumed=F('consumed')+1) != 1:
                raise CreditDenied('Daily allowance unavailable')
    except DatabaseError as exc:
        raise CreditDenied('Provider allowance storage unavailable') from exc


def change_allowance(owner, *, provider, action, daily=None, monthly=None, evidence=None, confirmed=False):
    from django.db import transaction
    from django.utils import timezone
    from .models import ProviderCreditMonthR94
    from .infra_reservation_r97 import lock_gate, verified_owner
    from .provider_credit_rules_r94 import CAPS
    if provider not in CAPS or action not in ('approve','revoke'):
        raise ValueError('Invalid allowance action')
    with transaction.atomic():
        lock_gate(); owner=verified_owner(owner)
        month,_=window(timezone.now())
        rows=ProviderCreditMonthR94.objects.filter(month=month,provider=provider)
        if action=='revoke':
            if rows.update(enabled=False)!=1:raise ValueError('No current allowance')
            row=rows.get()
            _audit_allowance(owner,row,'revoke')
            return row
        if not valid_policy(provider,daily,monthly,evidence,confirmed):
            raise ValueError('Valid zero-charge and hard-cap evidence required')
        row,created=rows.get_or_create(defaults=dict(daily_limit=daily,monthly_limit=monthly,
            enabled=True,zero_charge=True,evidence=evidence.strip(),approved_by=owner),provider=provider,month=month)
        if not created:
            # Reapprove an explicitly disabled allowance only. Do not recreate
            # the month/day records or reset consumed/ambiguous attempts.
            if row.enabled:raise ValueError('Current enabled allowance cannot be replaced or reset')
            if monthly<=row.consumed:raise ValueError('No remaining monthly credit')
            row.daily_limit=daily;row.monthly_limit=monthly;row.evidence=evidence.strip()
            row.enabled=True;row.zero_charge=True;row.approved_by=owner
            row.save(update_fields=['daily_limit','monthly_limit','evidence','enabled','zero_charge','approved_by'])
            # A previous hard-cap observation must never authorize a reapproval.
            from .models import ProviderObservationR96
            ProviderObservationR96.objects.create(allowance=row,observed_at=timezone.now(),remaining_credits=0,
                local_consumed=row.consumed,effective_limit=monthly,hard_cap_confirmed=False,
                evidence='Fresh provider observation required after reapproval',owner=owner)
        _audit_allowance(owner,row,'approve' if created else 'reapprove')
        return row


def _audit_allowance(owner,row,action):
    from uuid import uuid4
    from cwic.models import DomainEvent
    DomainEvent.objects.create(key='infra-allowance:'+uuid4().hex,kind='infra.allowance_change',payload={
        'provider':row.provider,'month':row.month.isoformat(),'owner':str(owner.pk),'action':action,
        'consumed':row.consumed,'daily_limit':row.daily_limit,'monthly_limit':row.monthly_limit})


def available_for_refinement(provider):
    """Read-only screening before optional inference; reserve still authorizes network I/O."""
    from django.db import DatabaseError
    from django.utils import timezone
    from .models import ProviderCreditMonthR94, ProviderCreditDayR94
    from .infra_budget_r96 import current_budget, provider_evidence
    try:
        now=timezone.now();month,day=window(now)
        if not current_budget(now)['admission_allowed']:return False
        policy=ProviderCreditMonthR94.objects.filter(provider=provider,month=month,enabled=True,approved_by__is_active=True,approved_by__is_staff=True,approved_by__is_superuser=True,approved_by__email_verified=True).first()
        if not policy or not valid_policy(provider,policy.daily_limit,policy.monthly_limit,policy.evidence,policy.zero_charge) or policy.consumed>=policy.monthly_limit or not provider_evidence(policy,now):return False
        return not ProviderCreditDayR94.objects.filter(month_id=policy.pk,day=day,consumed__gte=policy.daily_limit).exists()
    except (DatabaseError,ValueError,TypeError,KeyError):return False
