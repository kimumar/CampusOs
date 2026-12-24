"""OWNER1 downstream monthly ledger close and correction workflow.

No methodology is accepted in this build. A later independently approved
methodology implementation must supply canonical, non-overlapping source
components, documented reserve treatment and beneficiary allocations. Uploaded
documents or environment flags alone cannot substitute for that implementation.
"""
from zoneinfo import ZoneInfo
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.db.models import Q
from cwic.models import DomainEvent, FinanceClose, FinanceAttachment
from cwic.services import record_event
from cwic.finance055k import source_evidence
from .business_m09 import owner, current
from .models import AmbassadorAppointmentM12, AmbassadorServicePeriodM12, RewardLedgerEntryM14
from .university_profit_rules_m54a import monthly_period
from .university_profit_close_rules_r349 import compile_close, correction_delta, digest

CATEGORY='university_month_profit'
KIND='finance.university_month_close_r349'
# An accepted implementation must provide (earliest eligible month, verifier).
# Verifier returns exact canonical components/reserves/allocations from reviewed
# sources, not arbitrary client amounts. No inferred methodology or activation.
ACCEPTED_METHODOLOGIES={}


def _method(sha, start):
    record=ACCEPTED_METHODOLOGIES.get(sha)
    if record is None or getattr(settings,'CW_UNIVERSITY_MONTHLY_PROFIT_ENABLED',False) is not True:
        raise ValueError('University profit methodology and activation not accepted')
    effective,verifier=record
    if start<effective:raise ValueError('No retroactive replacement profit pool')
    return verifier


def _key(month,revision):
    return f'owner1-month:{month}:{revision}'


def _latest(month):
    return DomainEvent.objects.filter(kind=KIND,payload__month=month).order_by('-pk').first()


def _source_key(event,appointment):
    return f'owner1-month-close:{event.pk}:appointment:{appointment}'


def _expected(event,appointment,university):
    return next((x['delta_kobo'] for x in event.payload['deltas'] if x['appointment_id']==appointment and x['university_id']==university),0)


def require_accrual(*,beneficiary,source_key,source_type,source_id,amount_kobo,policy,appointment,university,window_start,window_end,metadata,cash_eligible):
    """Shared writer prohibits detached, premature or directly cash-eligible accruals."""
    if source_type!=KIND or not appointment or not university or not policy or cash_eligible:
        raise ValueError('Canonical held monthly profit source required')
    event=DomainEvent.objects.get(pk=source_id,kind=KIND)
    payload=event.payload
    _method(payload['methodology_sha256'],window_start)
    if digest({k:v for k,v in payload.items() if k!='close_digest'})!=payload['close_digest']:
        raise ValueError('Monthly close evidence changed')
    source_evidence(payload['methodology_sha256']);source_evidence(payload['source_sha256'])
    if (payload['policy_id']!=policy.pk or appointment.user_id!=beneficiary.pk
            or appointment.university_id!=university.pk or source_key!=_source_key(event,appointment.pk)
            or payload['start']!=window_start.isoformat() or payload['end']!=window_end.isoformat()
            or metadata!={'close_digest':payload['close_digest'],'month':payload['month']}
            or _expected(event,appointment.pk,university.pk)!=amount_kobo):
        raise ValueError('Monthly profit accrual source mismatch')


def require_correction(entry, amount, source_key, reason):
    prefix='owner1-month-correction:'
    if not source_key.startswith(prefix):raise ValueError('Canonical monthly correction required')
    fields=source_key[len(prefix):].split(':')
    if len(fields)!=2 or not all(x.isdigit() for x in fields) or int(fields[1])!=entry.pk:raise ValueError('Monthly correction identity mismatch')
    event=DomainEvent.objects.get(pk=int(fields[0]),kind=KIND)
    p=event.payload
    if (event.pk<=entry.source_id or p['month']!=entry.metadata.get('month') or p['reason']!=reason.strip()
            or digest({k:v for k,v in p.items() if k!='close_digest'})!=p['close_digest']
            or {'entry_id':entry.pk,'amount_kobo':amount} not in p['reversals']):
        raise ValueError('Monthly correction allocation mismatch')
    _method(p['methodology_sha256'],entry.window_start)
    source_evidence(p['source_sha256'])


def _rows(month):
    return RewardLedgerEntryM14.objects.filter(category=CATEGORY,metadata__month=month).select_related('appointment','university','beneficiary','policy')


def require_entry(entry):
    """Revalidate the historical source and every correction before release/payout."""
    from .financial_core_m14 import _entry_net, _journal_reference, _payable_account
    event=DomainEvent.objects.get(pk=entry.source_id,kind=KIND)
    p=event.payload
    if (entry.source_type!=KIND or entry.source_key!=_source_key(event,entry.appointment_id)
            or entry.metadata!={'close_digest':p['close_digest'],'month':p['month']}
            or entry.policy_id!=p['policy_id'] or entry.appointment.user_id!=entry.beneficiary_id
            or entry.appointment.university_id!=entry.university_id
            or _expected(event,entry.appointment_id,entry.university_id)!=entry.amount_kobo
            or p['start']!=entry.window_start.astimezone(ZoneInfo('Africa/Lagos')).isoformat()
            or p['end']!=entry.window_end.astimezone(ZoneInfo('Africa/Lagos')).isoformat()):
        raise ValueError('Monthly profit liability binding conflict')
    if digest({k:v for k,v in p.items() if k!='close_digest'})!=p['close_digest']:
        raise ValueError('Monthly close evidence changed')
    source_evidence(p['methodology_sha256']);source_evidence(p['source_sha256'])
    expected=[('commission_expense',entry.amount_kobo,0),(_payable_account(entry.category,entry.appointment_id),0,entry.amount_kobo)]
    if not entry.journal_entry_id or entry.journal_entry.reference!=_journal_reference('m14-accrual:',entry.source_key) or sorted(entry.journal_entry.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expected):
        raise ValueError('Monthly profit accrual journal mismatch')
    prior=0
    for reversal in entry.reversals.select_related('journal_entry').order_by('pk'):
        prefix=f'owner1-month-correction:'
        key=reversal.source_key
        if not key.startswith(prefix):raise ValueError('Unbound university profit correction')
        fields=key[len(prefix):].split(':')
        if len(fields)!=2 or not all(x.isdigit() for x in fields) or int(fields[1])!=entry.pk:raise ValueError('Correction source mismatch')
        correction=DomainEvent.objects.get(pk=int(fields[0]),kind=KIND)
        cp=correction.payload
        if (cp['month']!=p['month'] or correction.pk<=event.pk or
                not any(x=={'entry_id':entry.pk,'amount_kobo':reversal.amount_kobo} for x in cp['reversals'])):
            raise ValueError('Correction allocation mismatch')
        if digest({k:v for k,v in cp.items() if k!='close_digest'})!=cp['close_digest']:raise ValueError('Correction evidence changed')
        source_evidence(cp['source_sha256'])
        lines=[('commission_expense',0,reversal.amount_kobo)]
        if reversal.receivable_kobo:lines.append(('ambassador_receivable',reversal.receivable_kobo,0))
        if reversal.amount_kobo>reversal.receivable_kobo:lines.append(('ambassador_payable',reversal.amount_kobo-reversal.receivable_kobo,0))
        if not reversal.journal_entry_id or sorted(reversal.journal_entry.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(lines):raise ValueError('Correction journal mismatch')
        prior+=reversal.amount_kobo
    if prior>entry.amount_kobo or _entry_net(entry)!=entry.amount_kobo-prior:raise ValueError('Monthly profit correction exceeds liability')
    return entry


@transaction.atomic
def close_month(actor,start,end,methodology_sha256,source_sha256,expected_revision,reason,attested):
    """Apply accepted source to existing ledger; revisions are append-only, never transfers."""
    from .financial_core_m14 import _gate,_lock_business,_entry_net,create_accrual,reverse_accrual
    owner(actor,lock=True);_gate();_lock_business()
    start,end=monthly_period(start,end,timezone.now())
    verifier=_method(methodology_sha256,start)
    if attested is not True or type(expected_revision) is not int or expected_revision<0 or not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Explicit owner approval and revision required')
    if methodology_sha256==source_sha256:raise ValueError('Separate methodology and period evidence required')
    for sha in (methodology_sha256,source_sha256):
        source_evidence(sha)
        if not FinanceAttachment.objects.filter(sha256=sha,uploaded_by=actor).exists():raise ValueError('Owner-reviewed evidence required')
    month=start.date().isoformat()
    old=_latest(month)
    previous=old.payload if old else None
    if previous and previous['source_sha256']==source_sha256:
        if previous['methodology_sha256']!=methodology_sha256 or previous['revision'] not in (expected_revision,expected_revision+1):raise ValueError('Conflicting close replay')
        for entry in _rows(month):require_entry(entry)
        return old
    if expected_revision!=(previous['revision'] if previous else 0):raise ValueError('Monthly close revision changed')
    if DomainEvent.objects.filter(kind=KIND,payload__source_sha256=source_sha256).exists():raise ValueError('Period evidence already allocated')
    if not FinanceClose.objects.select_for_update().filter(pk=1,closed_before__gte=end).exists():raise ValueError('Close accounting period first')
    policy,_=current(start)
    if not policy or (previous and previous['policy_id']!=policy.pk):raise ValueError('Frozen effective policy required')
    # The accepted implementation owns canonical attribution, cost/tax/reserve
    # and adverse-case evidence validation, including correction provenance.
    verified=verifier(actor,start,end,source_sha256,previous)
    sources,reserves,allocations=verified['sources'],verified['reserves'],verified['allocations']
    ids={x['appointment_id'] for x in allocations} if isinstance(allocations,list) else set()
    if len(ids)>5000:raise ValueError('Beneficiary bound exceeded')
    appointments={a.pk:a for a in AmbassadorAppointmentM12.objects.filter(pk__in=ids).select_related('university','user')}
    roster={}
    for a in appointments.values():
        if not AmbassadorServicePeriodM12.objects.filter(appointment=a,starts_at__lt=end,expires_at__gt=start).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=start)).exists():raise ValueError('Missing historical beneficiary service')
        roster[a.pk]=a.university_id
    plan=compile_close(sources,reserves,allocations,roster)
    old_plan=previous['plan'] if previous else []
    deltas=correction_delta(old_plan,plan)
    entries=list(_rows(month).select_for_update(of=('self',)).order_by('pk')[:5001])
    if len(entries)>5000:raise ValueError('Monthly liability history exceeds bound')
    net={}
    for entry in entries:
        require_entry(entry)
        k=(entry.university_id,entry.appointment_id);net[k]=net.get(k,0)+_entry_net(entry)
    expected={(p['university_id'],a['appointment_id']):a['amount_kobo'] for p in old_plan for a in p['allocations']}
    if {k:v for k,v in net.items() if v}!=expected:raise ValueError('Prior close and ledger do not reconcile')
    reversals=[]
    for d in deltas:
        remaining=-d['delta_kobo']
        if remaining<=0:continue
        for entry in reversed(entries):
            if (entry.university_id,entry.appointment_id)!=(d['university_id'],d['appointment_id']):continue
            n=min(remaining,_entry_net(entry))
            if n:reversals.append({'entry_id':entry.pk,'amount_kobo':n});remaining-=n
            if not remaining:break
        if remaining:raise ValueError('Correction exceeds original liability')
    payload={'month':month,'start':start.isoformat(),'end':end.isoformat(),'revision':expected_revision+1,
             'previous_id':old.pk if old else None,'methodology_sha256':methodology_sha256,'source_sha256':source_sha256,
             'policy_id':policy.pk,'plan':plan,'deltas':deltas,'reversals':reversals,'reason':reason.strip(),'actor':str(actor.pk)}
    payload['close_digest']=digest(payload)
    event=record_event(key=_key(month,payload['revision']),kind=KIND,payload=payload)
    for d in deltas:
        if d['delta_kobo']<=0:continue
        a=appointments[d['appointment_id']]
        create_accrual(category=CATEGORY,beneficiary=a.user,source_key=_source_key(event,a.pk),source_type=KIND,
                       source_id=event.pk,amount_kobo=d['delta_kobo'],policy=policy,appointment=a,university=a.university,
                       window_start=start,window_end=end,cash_eligible=False,metadata={'close_digest':payload['close_digest'],'month':month})
    for r in reversals:
        entry=next(e for e in entries if e.pk==r['entry_id'])
        reverse_accrual(entry,r['amount_kobo'],f'owner1-month-correction:{event.pk}:{entry.pk}',reason.strip())
    return event
