"""Local owner attestations and read-only admission; no payment/paid service calls."""
from datetime import datetime, timezone as utc
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from .infra_budget_rules_r96 import budget, fresh, reduced_limit
from .provider_credit_rules_r94 import window
from .infra_reservation_r97 import lock_gate, overlay
from .models import InfrastructureObservationR96, ProviderObservationR96, ProviderCreditMonthR94, StudentUser, InfrastructureReservationR97
from .infra_reconcile_rules_r112 import reconcile, settlement_keys

OWNER = dict(is_active=True,is_superuser=True,is_staff=True,email_verified=True)


def owner_valid(owner):
    return bool(owner and all(getattr(owner,k,False) is v for k,v in OWNER.items()))


def evidence_text(value):
    if not isinstance(value,str) or not 12<=len(value.strip())<=240:
        raise ValueError('Provide an evidence reference (no API keys or credentials)')
    return value.strip()


def recorded_cost(now, *, with_fingerprint=False):
    from cwic.models import JournalLine
    from .worker_rules_m07 import INFRASTRUCTURE_ACCOUNTS
    month,_ = window(now)
    start = datetime(month.year,month.month,1,tzinfo=utc.utc)
    rows=JournalLine.objects.filter(account__in=INFRASTRUCTURE_ACCOUNTS,
        entry__occurred_at__gte=start,entry__occurred_at__lte=now)
    if with_fingerprint:
        from hashlib import sha256
        digest=sha256(); total=0
        for pk,account,debit,credit in rows.order_by('pk').values_list('pk','account','debit_kobo','credit_kobo').iterator(chunk_size=500):
            total+=debit-credit
            digest.update(f'{pk}:{account}:{debit}:{credit}\n'.encode())
        return total,digest.hexdigest()
    total=rows.aggregate(d=Sum('debit_kobo'),c=Sum('credit_kobo'))
    return (total['d'] or 0)-(total['c'] or 0)


def matched_settlements(month, keys, now):
    keys=settlement_keys(keys)
    if not keys:return {}
    start=datetime(month.year,month.month,1,tzinfo=utc.utc)
    rows=dict(InfrastructureReservationR97.objects.filter(pk__in=keys,state='settled',
        settled_at__gte=start,settled_at__lte=now).values_list('pk','settled_kobo'))
    if set(rows)!=set(keys):raise ValueError('Matched settlement not recorded in current month')
    return rows


def current_budget(now=None, *, recorded=None):
    now=now or timezone.now()
    month,_=window(now)
    row=InfrastructureObservationR96.objects.filter(month=month).select_related('owner').order_by('-observed_at','-pk').first()
    if row is None:return {'admission_allowed':False,'state':'missing budget evidence'}
    from datetime import timedelta
    evidence_status={'observed_at':row.observed_at.isoformat(),'expires_at':(row.observed_at+timedelta(hours=24)).isoformat()}
    if not owner_valid(row.owner) or not fresh(row.observed_at,now):
        return {'admission_allowed':False,'state':'stale or revoked budget evidence',**evidence_status}
    try:
        snapshot=row.reconciliation_r112
        if not isinstance(snapshot,dict) or set(snapshot)!= {'ledger_overlap_kobo','ledger_fingerprint','matched_settlements'}:
            raise ValueError('New reconciled evidence required')
        matches=snapshot['matched_settlements']
        if not isinstance(matches,dict) or matched_settlements(month,list(matches),row.observed_at)!=matches:
            raise ValueError('Matched settlement history changed')
        pending,settled=overlay(month)
        # Never substitute a differently scoped reporting total for admission.
        if snapshot['ledger_overlap_kobo']:
            ledger,fingerprint=recorded_cost(now,with_fingerprint=True)
            if fingerprint!=snapshot['ledger_fingerprint']:raise ValueError('Ledger changed; re-attest overlap')
        else:ledger=recorded_cost(now)
        result=reconcile(row.actual_kobo,row.committed_kobo,row.reserved_kobo,row.projected_kobo,
            ledger,snapshot['ledger_overlap_kobo'],pending,settled,sum(matches.values()))
    except (ValueError,TypeError,OverflowError):
        return {'admission_allowed':False,'state':'accounting evidence requires review',**evidence_status}
    return {**result,'state':'owner-attested; not independently verified',**evidence_status}


def provider_evidence(policy, now):
    row=ProviderObservationR96.objects.filter(allowance=policy).select_related('owner').order_by('-observed_at','-pk').first()
    return bool(row and owner_valid(row.owner) and fresh(row.observed_at,now) and row.hard_cap_confirmed
                and policy.monthly_limit<=row.effective_limit and policy.consumed>=row.local_consumed
                and policy.consumed-row.local_consumed<row.remaining_credits)


@transaction.atomic
def observe_budget(owner, *, actual, committed, reserved, projected, evidence, ledger_overlap=0, matched_keys=()):
    lock_gate()
    owner=StudentUser.objects.select_for_update().get(pk=owner.pk)
    if not owner_valid(owner):raise ValueError('Verified active owner required')
    now=timezone.now();month,_=window(now)
    matches=matched_settlements(month,matched_keys,now)
    pending,settled=overlay(month)
    ledger,fingerprint=recorded_cost(now,with_fingerprint=True) if ledger_overlap else (recorded_cost(now),None)
    reconcile(actual,committed,reserved,projected,ledger,ledger_overlap,pending,settled,sum(matches.values()))
    return InfrastructureObservationR96.objects.create(month=month,observed_at=now,actual_kobo=actual,
        committed_kobo=committed,reserved_kobo=reserved,projected_kobo=projected,evidence=evidence_text(evidence),owner=owner,
        reconciliation_r112={'ledger_overlap_kobo':ledger_overlap,'ledger_fingerprint':fingerprint,'matched_settlements':matches})


@transaction.atomic
def observe_provider(owner, *, provider, remaining, hard_cap, evidence):
    lock_gate()
    owner=StudentUser.objects.select_for_update().get(pk=owner.pk)
    if not owner_valid(owner):raise ValueError('Verified active owner required')
    now=timezone.now();month,_=window(now)
    row=ProviderCreditMonthR94.objects.select_for_update().filter(provider=provider,month=month).first()
    if row is None:raise ValueError('Current provider allowance required')
    if type(remaining) is not int or not 0<=remaining<=2**31-1 or type(hard_cap) is not bool:
        raise ValueError('Invalid external provider evidence')
    limit=reduced_limit(row.monthly_limit,row.consumed,remaining)
    # Retain the original limit if zero to satisfy the legacy allowance validator;
    # disable the row instead. A revoked/exhausted row is never re-enabled here.
    if not hard_cap or limit<=row.consumed:
        row.enabled=False
    if limit>0:
        row.monthly_limit=limit
        row.daily_limit=min(row.daily_limit,limit)
    row.save(update_fields=['enabled','monthly_limit','daily_limit'])
    return ProviderObservationR96.objects.create(allowance=row,observed_at=now,remaining_credits=remaining,
        local_consumed=row.consumed,effective_limit=limit,hard_cap_confirmed=hard_cap,
        evidence=evidence_text(evidence),owner=owner)
