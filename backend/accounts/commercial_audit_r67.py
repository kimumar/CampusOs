"""Read-only source-to-journal reconciliation for M15 and direct campaigns.
Never repair or rebook historical money automatically.
"""
from cwic.models import DomainEvent, BankMovement055m, JournalEntry
from cwic.finance055k import source_evidence
from .models import CommercialAgreementM15,RewardLedgerEntryM14
from .commercial_collection_rules_m15 import collection_lines,refund_lines
from .commercial_advance_r66 import advance_rows,state,EARN
from .campaign_finance_r65 import CONTRACT,reconcile


def exact(journal,reference,date,lines):
    if journal.reference!=reference or journal.occurred_at!=date or sorted(journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(lines):raise ValueError('Commercial journal mismatch')


def movement(m,kind,signed,reference,lines):
    source_evidence(m.evidence_sha256)
    if m.kind!=kind or m.statement.signed_kobo!=signed:raise ValueError('Commercial bank movement mismatch')
    exact(m.journal,reference,m.statement.occurred_at,lines)


def agreement_state(agreement):
    source_evidence(agreement.contract_sha256);advanced=advance_rows(agreement).exists()
    if advanced:state(agreement)
    from .m15_receipt_r87 import settlement_context
    gross=refunded=tax_recovered=cost_recovered=0;seen=set();recognition=[]
    for s in agreement.settlements.select_related('movement__statement','movement__journal','tax_movement__statement','tax_movement__journal','direct_cost_movement__statement','direct_cost_movement__journal').order_by('pk'):
        source_evidence(s.delivery_sha256);n=s.amount_kobo;eligible=n-s.tax_kobo-s.direct_cost_kobo;reward,lines=collection_lines(n,agreement.rate_bps,eligible);m=s.movement;context,_=settlement_context(s)
        if s.eligible_net_kobo!=eligible or s.commission_kobo!=reward or context.occurred_at<agreement.signed_at:raise ValueError('Commercial settlement terms mismatch')
        fee=0
        if advanced:
            e=DomainEvent.objects.get(kind=EARN,payload__settlement=s.pk);j=JournalEntry.objects.get(pk=e.payload['journal']);fee=DomainEvent.objects.get(pk=e.payload['advance']).payload.get('provider_fee',0)
        else:
            movement(m,'commercial_collection_m15',n,f'm15-commercial:{agreement.pk}:{m.statement_id}',lines);j=m.journal
        for cost,amount,kind,account,tag in ((s.tax_movement,s.tax_kobo,'commercial_tax_payment_m15','tax_payable','tax'),(s.direct_cost_movement,s.direct_cost_kobo-fee,'commercial_direct_cost_m15','commercial_direct_cost_expense','cost')):
            if bool(cost)!=bool(amount):raise ValueError('Missing cost evidence')
            if cost:
                if cost.statement.occurred_at<context.occurred_at or cost.pk in seen:raise ValueError('Cost chronology or reuse')
                movement(cost,kind,-amount,f'm15-commercial-{tag}:{agreement.pk}:{cost.statement_id}',[(account,amount,0),('bank',0,amount)]);seen.add(cost.pk)
        entry=RewardLedgerEntryM14.objects.filter(source_key=f'commercial-settlement:{s.pk}').first()
        if bool(entry)!=bool(reward):raise ValueError('Commercial commission source missing or unexpected')
        if entry and (entry.category!='commercial_commission' or entry.source_type!='commercial_settlement' or entry.source_id!=s.pk or entry.amount_kobo!=reward or entry.journal_entry_id!=j.pk or entry.beneficiary_id!=agreement.lead.appointment.user_id or entry.appointment_id!=agreement.lead.appointment_id or entry.policy_id!=agreement.policy_id):raise ValueError('Commercial commission ledger mismatch')
        prior=prior_reward=0;reversal_ids=set()
        from .m15_refund_time_r86 import refund_time
        last_refund_at=j.occurred_at
        for r in s.refunds.select_related('movement__statement','movement__journal','zero_batch').order_by('pk'):
            rm=r.movement;reversal=entry.reversals.filter(source_key=f'commercial-refund:{r.pk}').first() if entry else None
            reverse,rlines=refund_lines(n,reward,prior,prior_reward,r.amount_kobo,reversal.receivable_kobo if reversal else 0)
            at=refund_time(r)
            if r.commission_reversed_kobo!=reverse or bool(reversal)!=bool(reverse) or at<last_refund_at:raise ValueError('Commercial refund commission or chronology mismatch')
            last_refund_at=at
            if r.zero_batch_id or rm.kind in ('m15_case_batch_r72','campaign_batch_r67'):
                from .grouped_reversal_r72 import validated_part
                _,rj=validated_part(agreement,'refund',r.pk)
            else:rj=rm.journal
            if reversal:
                if reversal.amount_kobo!=reverse or reversal.journal_entry_id!=rj.pk:raise ValueError('Commercial reversal ledger mismatch')
                reversal_ids.add(reversal.pk)
            if not r.zero_batch_id and rm.kind not in ('m15_case_batch_r72','campaign_batch_r67'):
                movement(rm,'commercial_refund_m15',-r.amount_kobo,f'm15-commercial-refund:{rm.statement_id}',rlines)
                if rm.pk in seen:raise ValueError('Commercial movement reused')
                seen.add(rm.pk)
            prior+=r.amount_kobo;prior_reward+=reverse
        if entry and entry.reversals.exclude(pk__in=reversal_ids).exists():raise ValueError('Additional commercial commission reversal requires review')
        if m:
            if m.pk in seen:raise ValueError('Commercial movement reused')
            seen.add(m.pk)
        from .cost_recovery_m15_r12 import recovery_totals
        recovered=recovery_totals(s)
        tax_recovered+=recovered['tax'];cost_recovered+=recovered['direct_cost']
        recognition.append({'settlement':s.pk,'journal':j.pk,'recognized_at':j.occurred_at,'gross_kobo':n,'refund_kobo':prior})
        gross+=n;refunded+=prior
    if gross>agreement.amount_kobo:raise ValueError('Agreement overcollected')
    from .commercial_advance_r66 import bound
    c=bound(agreement.pk)
    from .commercial_reversal_r68 import KIND,validate
    for event in DomainEvent.objects.filter(kind=KIND,payload__agreement=agreement.pk).iterator(chunk_size=100):validate(event,agreement)
    if c and c.payload['terms']['kind']=='challenge':
        from .ambassador_prize_r68 import summary
        summary(c.payload['identity'])
    return {'gross':gross,'refunded':refunded,'tax_recovered':tax_recovered,'cost_recovered':cost_recovered,'recognition':recognition}


def weekly_snapshot_state(row):
    """Compare a current historical report against verified local commercial evidence.
    A later refund may legitimately make a snapshot stale; the existing report
    refresh worker appends a correction, never mutating historical snapshots.
    """
    from datetime import date,datetime,time,timedelta
    from .performance_m12_r12 import commercial_week_projection,ZONE
    from .models import AmbassadorAppointmentM12,AmbassadorServicePeriodM12
    from django.db.models import Exists,OuterRef,Q
    p=row.payload;day=date.fromisoformat(p['week']);end=day+timedelta(days=7)
    if day.weekday()!=0 or p['end_exclusive']!=end.isoformat():raise ValueError('Weekly report dates conflict')
    individuals=p['individuals'];ids=[x['appointment'] for x in individuals]
    if len(ids)!=len(set(ids)) or len(ids)>5000:raise ValueError('Weekly report roster conflict')
    start_dt=datetime.combine(day,time.min,ZONE);end_dt=datetime.combine(end,time.min,ZONE)
    overlaps=AmbassadorServicePeriodM12.objects.filter(appointment_id=OuterRef('pk'),starts_at__lt=end_dt,expires_at__gt=start_dt).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=start_dt))
    roster=set(AmbassadorAppointmentM12.objects.filter(Exists(overlaps)).values_list('pk',flat=True)[:5001])
    if roster!=set(ids):raise ValueError('Weekly report roster requires refreshed review')
    projection={}
    for offset in range(0,len(ids),200):
        projection.update(commercial_week_projection(ids[offset:offset+200],start_dt,end_dt))
    for entry in individuals:
        actual=projection[entry['appointment']]
        if entry.get('gross_collected_kobo')!=actual['gross_collected_kobo'] or entry.get('commercial_evidence')!=actual['commercial_evidence'] or entry['metrics'].get('funded_contracts')!=actual['funded_contracts']:
            raise ValueError('Historical commercial report requires refreshed review')
    return True


def audit_summary(*, exhaustive=False):
    """Operator-invoked bounded diagnostic. No writes and no claim of full history if truncated."""
    from django.core.exceptions import ObjectDoesNotExist
    errors=(ValueError,KeyError,TypeError,ObjectDoesNotExist,AttributeError,OverflowError)
    issues=[];count=0;truncated=False
    from .campaign_settlement_r67 import BATCH,validate_batch
    from .campaigns_r64 import PREFIX
    from .group_d_r70 import checked_final
    from django.db.models import Max
    latest_reports=DomainEvent.objects.filter(kind='business.weekly_performance_r12',payload__week__isnull=False).order_by().values('payload__week').annotate(last=Max('pk')).values('last')
    for name,query,check in [('direct',DomainEvent.objects.filter(kind=CONTRACT),reconcile),('M15',CommercialAgreementM15.objects.all(),agreement_state),('provider_batch',DomainEvent.objects.filter(kind=BATCH),validate_batch),('challenge_result',DomainEvent.objects.filter(kind=PREFIX+'final_result'),lambda row:checked_final(row.payload['campaign'])),('weekly_report',DomainEvent.objects.filter(pk__in=latest_reports),weekly_snapshot_state)]:
        if exhaustive:rows=query.order_by('pk').iterator(chunk_size=100)
        else:
            sample=list(query.order_by('pk')[:501]);truncated|=len(sample)>500;rows=sample[:500]
        for r in rows:
            count+=1
            try:check(r)
            except errors:issues.append({'kind':name,'id':r.pk})
    return {'checked':count,'conflicts':issues,'truncated':truncated,'passed':not issues and not truncated}
