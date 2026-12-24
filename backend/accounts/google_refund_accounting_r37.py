"""Ordinary Google final refund principal accounting after exact original bank match.
Append-only principal adjustments, using the existing proportional earned/deferred
reversal rule. Bank debit matching is a separate explicit, evidence-backed action.
No refund request, transfer, inferred fee/tax or promotional adjustment.
"""
from datetime import datetime,time,timezone as tz
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from cwic.models import DomainEvent,JournalEntry,BankStatementLine,BankMovement055m,FinanceClose
from cwic.services import record_event,post_journal
from cwic.finance_math051 import earned_amount
from .models import CampusBusinessSettings,GoogleSettlementAllocationM01,GoogleOrderM01,CommerceScanCursorM01
from .financial_evidence_rules_r37 import exact_journal,refund_increment
from .google_refund_evidence_r36 import verified_refund_allocation

KIND='finance.google_refund_principal_r37'
BANK_KIND='google_refund_principal_r37'


def _lock():
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)


def _gate():
    from .financial_core_m14 import _gate as finance_gate
    finance_gate()
    if not getattr(settings,'CW_GOOGLE_SETTLEMENT_ENABLED',False):raise ValueError('Google accounting unavailable')


def _lines(journal):return list(journal.lines.values_list('account','debit_kobo','credit_kobo'))


def _original_earned(order):
    entries=JournalEntry.objects.filter(Q(reference__startswith=f'google-earned:{order.pk}:')|Q(reference=f'google-earned-final:{order.pk}')|Q(reference__startswith=f'google-retained-earned:{order.pk}:')).prefetch_related('lines').order_by('pk')
    total=0
    for journal in entries:
        lines=_lines(journal);amount=sum(c for a,d,c in lines if a=='subscription_revenue')
        if amount<=0:raise ValueError('Invalid service recognition journal')
        exact_journal(lines,[('deferred_revenue',amount,0),('subscription_revenue',0,amount)])
        total+=amount
    return total


def _prior(order,allocation):
    prior=earned_reversed=0
    events=list(DomainEvent.objects.filter(kind=KIND,key__startswith=f'm14-google-refund:{order.pk}:').order_by('pk')[:501])
    if len(events)>500:raise ValueError('Refund history exceeds review capacity')
    for event in events:
        p=event.payload
        if p.get('order')!=order.pk or p.get('allocation')!=allocation.pk or p.get('gross_kobo')!=allocation.gross_kobo or p.get('prior_kobo')!=prior:raise ValueError('Refund chain identity changed')
        cumulative=p.get('cumulative_kobo');recognized=p.get('recognized_before_kobo')
        lines=refund_increment(allocation.gross_kobo,prior,cumulative,recognized)
        if not lines or event.key!=f'm14-google-refund:{order.pk}:{cumulative}':raise ValueError('Invalid refund chain')
        journal=JournalEntry.objects.get(pk=p.get('journal'))
        if journal.reference!=f'google-refund-principal:{order.pk}:{cumulative}':raise ValueError('Refund journal identity conflict')
        exact_journal(_lines(journal),lines)
        earned_reversed+=sum(d for a,d,c in lines if a=='subscription_revenue');prior=cumulative
    if JournalEntry.objects.filter(reference__startswith=f'google-refund-principal:{order.pk}:').count()!=len(events):raise ValueError('Unlinked refund principal posting')
    return prior,earned_reversed


@transaction.atomic
def reconcile_one(order_id):
    _gate();_lock()
    order=GoogleOrderM01.objects.select_for_update().select_related('purchase__receipt').get(pk=order_id)
    from .google_itemised_settlement_r46 import has_itemised
    if has_itemised(order):return {'order':order.pk,'posted_kobo':0,'recognized_kobo':0,'money_moved':False}
    allocation=GoogleSettlementAllocationM01.objects.select_for_update().select_related('movement__statement','movement__journal').get(order=order)
    if (order.purchase.receipt.sandbox or order.purchase.receipt.provider!='google' or order.tax_kobo or order.state not in ('REFUNDED','PARTIALLY_REFUNDED') or not verified_refund_allocation(order,allocation)):
        raise ValueError('Final exact zero-tax refund and original posting required')
    # Posting lock is shared with accounting period close. Book a newly observed
    # principal adjustment in the current open period, never rewrite old entries.
    close,_=FinanceClose.objects.get_or_create(pk=1);close=FinanceClose.objects.select_for_update().get(pk=close.pk)
    now=timezone.now()
    if close.closed_before and now<close.closed_before:raise ValueError('Open posting period required')
    if order.event_at>now or order.event_at<allocation.movement.statement.occurred_at:raise ValueError('Refund chronology invalid')
    prior,earned_reversed=_prior(order,allocation)
    recognized=_original_earned(order)-earned_reversed
    lines=refund_increment(allocation.gross_kobo,prior,order.refund_kobo,recognized)
    if lines:
        journal=post_journal(reference=f'google-refund-principal:{order.pk}:{order.refund_kobo}',occurred_at=now,description='Provider-verified Google refund principal adjustment',lines=lines)
        record_event(key=f'm14-google-refund:{order.pk}:{order.refund_kobo}',kind=KIND,payload={'order':order.pk,'allocation':allocation.pk,'gross_kobo':allocation.gross_kobo,'prior_kobo':prior,'cumulative_kobo':order.refund_kobo,'recognized_before_kobo':recognized,'journal':journal.pk,'provider_event_at':order.event_at.isoformat()})
        recognized-=sum(d for a,d,c in lines if a=='subscription_revenue')
    # Resume earned service recognition on only the retained principal. Never
    # infer entitlement or duplicate the ordinary unrefunded recognition worker.
    retained=allocation.gross_kobo-order.refund_kobo
    cutoff=datetime.combine(now.astimezone(tz.utc).date(),time.min,tzinfo=tz.utc)
    target=earned_amount(retained,order.service_start,order.service_end,cutoff)
    if not 0<=recognized<=retained:raise ValueError('Retained service recognition conflict')
    delta=max(0,target-recognized)
    if delta:
        post_journal(reference=f'google-retained-earned:{order.pk}:{order.refund_kobo}:{target}',occurred_at=now,description='Earned retained Google service revenue',lines=[('deferred_revenue',delta,0),('subscription_revenue',0,delta)])
    from .google_promotion_r45 import reconcile_discount
    reconcile_discount(order,allocation)
    return {'order':order.pk,'posted_kobo':order.refund_kobo-prior,'recognized_kobo':delta,'money_moved':False}


def reconcile_batch(limit=10):
    _gate()
    if type(limit) is not int or not 1<=limit<=30:raise ValueError('Invalid refund scan bound')
    from .commerce_recovery_cases_m01 import observe
    from .worker_run056y import checkpoint
    cursor,_=CommerceScanCursorM01.objects.get_or_create(name='m14-google-refund-principal')
    last=cursor.window_start
    rows=list(GoogleSettlementAllocationM01.objects.filter(order__refund_kobo__gt=0,pk__gt=last).order_by('pk').values_list('pk','order_id','order__order_id')[:limit])
    result={'checked':len(rows),'posted_kobo':0,'recognized_kobo':0,'review':0,'money_moved':False}
    for pk,order_id,reference in rows:
        checkpoint()
        try:
            item=reconcile_one(order_id)
            for key in ('posted_kobo','recognized_kobo'):result[key]+=item[key]
        except (ValueError,TypeError,KeyError,JournalEntry.DoesNotExist):
            observe('google','refund_principal_review',reference,reference=reference);result['review']+=1
    next_id=rows[-1][0] if len(rows)==limit else 0
    if not CommerceScanCursorM01.objects.filter(pk=cursor.pk,window_start=last).update(window_start=next_id,updated_at=timezone.now()):raise ValueError('Refund cursor changed')
    return result


@transaction.atomic
def match_debit(actor,statement_id,event_ids,evidence):
    """Match whole principal adjustments to one actual exact bank debit.
    Provider netting, fees and currency differences deliberately require review.
    """
    from .business_m09 import owner
    from cwic.finance053 import check
    from cwic.finance055k import source_evidence
    from cwic.accounting055m import unmatched
    owner(actor);_gate();_lock()
    if type(event_ids) is not list or not 1<=len(event_ids)<=500 or any(type(i) is not int or i<=0 for i in event_ids) or len(set(event_ids))!=len(event_ids):raise ValueError('Unique refund event IDs required')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence)
    match_key=f'm14-google-refund-bank:{line.pk}'
    previous=DomainEvent.objects.filter(key=match_key).first()
    def validated_events():
        from django.utils.dateparse import parse_datetime
        events=list(DomainEvent.objects.filter(pk__in=event_ids,kind=KIND).order_by('pk'))
        if len(events)!=len(event_ids):raise ValueError('Unknown principal event')
        total=0
        for event in events:
            p=event.payload
            order=GoogleOrderM01.objects.select_for_update().get(pk=p['order'])
            allocation=GoogleSettlementAllocationM01.objects.get(order=order)
            _prior(order,allocation)
            economic=parse_datetime(p['provider_event_at'])
            if economic is None or timezone.is_naive(economic) or economic>line.occurred_at:raise ValueError('Bank debit predates verified refund')
            total+=p['cumulative_kobo']-p['prior_kobo']
        if line.signed_kobo>=0 or total!=-line.signed_kobo:raise ValueError('Bank debit differs from exact principal adjustments')
        return events,total
    if previous:
        validated_events()
        movement=BankMovement055m.objects.get(statement=line,kind=BANK_KIND)
        if previous.payload!={'statement':line.pk,'events':sorted(event_ids),'amount_kobo':-line.signed_kobo,'evidence':evidence,'movement':movement.pk}:raise ValueError('Bank match replay conflict')
        if movement.evidence_sha256!=evidence or movement.journal.reference!=f'google-refund-bank:{line.pk}' or movement.journal.occurred_at!=line.occurred_at or previous.kind!='finance.google_refund_bank_r37':raise ValueError('Bank match identity conflict')
        for ident in event_ids:
            if not DomainEvent.objects.filter(key=f'm14-google-refund-bank-item:{ident}',kind='finance.google_refund_bank_item_r37',payload={'event':ident,'movement':movement.pk}).exists():raise ValueError('Bank match item evidence missing')
        exact_journal(_lines(movement.journal),[('provider_clearing',-line.signed_kobo,0),('bank',0,-line.signed_kobo)])
        return movement
    if line.signed_kobo>=0 or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Unmatched actual bank debit required')
    events,total=validated_events()
    for event in events:
        if DomainEvent.objects.filter(key=f'm14-google-refund-bank-item:{event.pk}').exists():raise ValueError('Refund principal already matched')
    journal=post_journal(reference=f'google-refund-bank:{line.pk}',occurred_at=line.occurred_at,description='Evidence-reviewed Google principal bank debit',lines=[('provider_clearing',total,0),('bank',0,total)])
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind=BANK_KIND,evidence_sha256=evidence,reviewed_by=actor)
    for event in events:record_event(key=f'm14-google-refund-bank-item:{event.pk}',kind='finance.google_refund_bank_item_r37',payload={'event':event.pk,'movement':movement.pk})
    record_event(key=match_key,kind='finance.google_refund_bank_r37',payload={'statement':line.pk,'events':sorted(event_ids),'amount_kobo':total,'evidence':evidence,'movement':movement.pk})
    return movement
