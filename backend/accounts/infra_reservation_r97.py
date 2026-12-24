"""Serialized cost-evidence decisions. Owner records existing authorized obligations only.
No charge, new service approval, bank movement or financial journal posting here.
Pending obligations across months and current settled amounts remain conservative overlays.
"""
from datetime import datetime, timezone as utc
from django.db import transaction,connection
from django.db.models import F,Sum,Q
from django.utils import timezone
from .models import InfrastructureGateR97,InfrastructureReservationR97,StudentUser
from .provider_credit_rules_r94 import window
from .infra_reservation_rules_r97 import validate_reservation,projected_admission,validate_settlement


def lock_gate(*,read_only=False):
    if transaction.get_autocommit():raise RuntimeError('Cost gate requires transaction')
    InfrastructureGateR97.objects.get_or_create(pk=1)
    # A real UPDATE serializes both PostgreSQL and SQLite decisions. SQLite
    # lock contention must fail closed. Never hold this lock during network I/O.
    rows=InfrastructureGateR97.objects.filter(pk=1)
    if read_only and connection.vendor=='postgresql':
        if rows.select_for_update().only('pk').first() is None:raise RuntimeError('Cost gate unavailable')
    elif rows.update(version=F('version')+(0 if read_only else 1))!=1:
        raise RuntimeError('Cost gate unavailable')


def overlay(month):
    # One statement gives a consistent view of both exposures, including
    # obligations from earlier months. Never cache across admission decisions.
    start=datetime(month.year,month.month,1,tzinfo=utc.utc)
    pending=Q(state='pending');settled=Q(state='settled',settled_at__gte=start)
    totals=InfrastructureReservationR97.objects.filter(pending|settled).aggregate(
        pending=Sum('amount_kobo',filter=pending),settled=Sum('settled_kobo',filter=settled))
    return totals['pending'] or 0,totals['settled'] or 0


def verified_owner(owner):
    from .infra_budget_r96 import owner_valid
    owner=StudentUser.objects.select_for_update().get(pk=owner.pk)
    if not owner_valid(owner):raise ValueError('Verified active owner required')
    return owner


@transaction.atomic
def reserve_obligation(owner, *, key, amount, purpose, evidence):
    from .infra_budget_r96 import evidence_text,current_budget
    key,amount,purpose=validate_reservation(key,amount,purpose);evidence=evidence_text(evidence)
    lock_gate();owner=verified_owner(owner)
    row=InfrastructureReservationR97.objects.filter(pk=key).first()
    if row:
        if (row.amount_kobo,row.purpose,row.evidence)!=(amount,purpose,evidence):raise ValueError('Obligation identity already used')
        return row
    now=timezone.now();month,_=window(now)
    if not projected_admission(current_budget(now),amount):raise ValueError('Insufficient verified budget')
    return InfrastructureReservationR97.objects.create(key=key,month=month,amount_kobo=amount,purpose=purpose,evidence=evidence,owner=owner)


@transaction.atomic
def settle_obligation(owner, *, key, amount, evidence):
    from .infra_budget_r96 import evidence_text
    amount=validate_settlement(amount);evidence=evidence_text(evidence)
    lock_gate();owner=verified_owner(owner)
    row=InfrastructureReservationR97.objects.select_for_update().filter(pk=key).first()
    if not row:raise ValueError('Unknown obligation')
    if row.state=='settled':
        if (row.settled_kobo,row.settlement_evidence)!=(amount,evidence):raise ValueError('Settlement already recorded')
        return row
    if row.state!='pending':raise ValueError('Unknown obligation state')
    row.state='settled';row.settled_kobo=amount;row.settlement_evidence=evidence;row.settled_at=timezone.now();row.settled_by=owner
    row.save(update_fields=['state','settled_kobo','settlement_evidence','settled_at','settled_by'])
    return row
