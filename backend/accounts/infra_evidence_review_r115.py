"""Scheduled read-only refresh of local evidence status and owner reminders.
External invoices and provider-side limits cannot be inferred from local
counters. Never renew observed_at or create an attestation automatically.
"""
from django.utils import timezone
from django.db.models import OuterRef, Subquery
from .models import InfrastructureObservationR96, ProviderObservationR96, ProviderCreditMonthR94
from .infra_budget_r96 import owner_valid, current_budget
from .provider_credit_rules_r94 import window, valid_policy
from .infra_evidence_rules_r115 import evidence_state


def review(now=None):
    now=now or timezone.now(); month,_=window(now)
    budget=InfrastructureObservationR96.objects.filter(month=month).select_related('owner').order_by('-observed_at','-pk').first()
    state=evidence_state(budget.observed_at if budget else None,now,valid=bool(budget and owner_valid(budget.owner)))
    # This recomputes local monetary exposure against the latest accepted
    # snapshot; stale or changed overlap remains fail-closed.
    admission=current_budget(now)
    if state in ('current','refresh_due') and not admission['admission_allowed']:
        state='review_required'
    latest=ProviderObservationR96.objects.filter(allowance_id=OuterRef('pk')).order_by('-observed_at','-pk')
    allowances=list(ProviderCreditMonthR94.objects.filter(month=month,enabled=True).select_related('approved_by').annotate(latest_observation=Subquery(latest.values('pk')[:1])).order_by('provider'))
    observations=ProviderObservationR96.objects.select_related('owner').in_bulk([r.latest_observation for r in allowances if r.latest_observation is not None])
    providers=[]
    for row in allowances:
        obs=observations.get(row.latest_observation)
        valid=bool(obs and owner_valid(row.approved_by) and valid_policy(row.provider,row.daily_limit,row.monthly_limit,row.evidence,row.zero_charge) and owner_valid(obs.owner) and obs.hard_cap_confirmed and row.monthly_limit<=obs.effective_limit and row.consumed>=obs.local_consumed)
        status=evidence_state(obs.observed_at if obs else None,now,valid=valid)
        if valid and row.consumed-obs.local_consumed>=obs.remaining_credits:status='exhausted'
        providers.append({'provider':row.provider,'state':status,'observed_at':obs.observed_at.isoformat() if obs else None})
    from cwic.models import DomainEvent
    readback=DomainEvent.objects.filter(kind='infra.usage_readback_result').order_by('-pk').values_list('payload',flat=True).first()
    return {'tavily_readback':readback or {'state':'manual_evidence_required'},'reviewed':1,'budget_state':state,'providers':providers,'reminders':int(state!='current')+sum(r['state']!='current' for r in providers),'checked_at':now.isoformat()}


def scheduled_review():
    from .infra_readback_r119 import refresh_tavily
    readback=refresh_tavily()
    return {**review(),'readback_attempt':readback}
