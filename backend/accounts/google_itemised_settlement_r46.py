"""Owner-reviewed Google itemisation for new, not previously legacy-posted orders.

Uses immutable DomainEvents and existing journal/bank primitives. No provider
writes or automatic withdrawals. Prior ordinary allocations are not silently
reinterpreted. A zero payout never fabricates a bank statement line.
"""
import re
from datetime import timedelta,timezone as utc
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, JournalEntry, BankStatementLine, BankMovement055m
from cwic.services import post_journal,record_event
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.accounting055m import unmatched
from cwic.finance_math051 import earned_amount
from .models import CampusBusinessSettings,GoogleOrderM01,GoogleSettlementAllocationM01,CommerceScanCursorM01,SettledPaymentEvidenceM13
from .financial_evidence_rules_r37 import exact_journal
from .google_itemised_rules_r46 import snapshot,order_lines,bank_lines,retained
from .policy_runtime_m09 import digest

BATCH='finance.google_itemised_batch_r46'
ORDER='finance.google_itemised_order_r46'
EARNED='finance.google_itemised_earned_r46'
MOVEMENT='google_itemised_r46'


def _gate():
    from .financial_core_m14 import _gate as finance_gate
    finance_gate()
    if not getattr(settings,'CW_GOOGLE_SETTLEMENT_ENABLED',False):raise ValueError('Google settlement unavailable')


def _lock():
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)


def _time(value):
    dt=parse_datetime(value) if isinstance(value,str) else None
    if dt is None or timezone.is_naive(dt):raise ValueError('Exact offset-aware time required')
    return dt


def _iso(dt):return dt.astimezone(utc.utc).isoformat()


def has_itemised(order):
    return DomainEvent.objects.filter(kind=ORDER,payload__order=order.pk).exists()


def _identity(order):
    return {'order':order.pk,'order_id':order.order_id,'purchase':order.purchase_id,'start':_iso(order.service_start),'end':_iso(order.service_end)}


def _journal(ident,ref,date,lines):
    j=JournalEntry.objects.get(pk=ident)
    if j.reference!=ref or j.occurred_at!=date:raise ValueError('Google itemised journal identity conflict')
    exact_journal(j.lines.values_list('account','debit_kobo','credit_kobo'),lines)
    return j


def _batch_identity(event):
    p=event.payload
    if event.kind!=BATCH or event.key!='google-itemised-batch:'+digest(p['reference']):raise ValueError('Google batch identity mismatch')
    source_evidence(p['evidence'])
    at=_time(p['at']); lines=bank_lines(p['net_kobo'],p['bank_kobo'])
    if lines:
        movement=BankMovement055m.objects.select_related('statement').get(pk=p['movement'])
        if movement.kind!=MOVEMENT or movement.evidence_sha256!=p['evidence'] or movement.statement_id!=p['statement'] or movement.statement.signed_kobo!=p['bank_kobo'] or movement.statement.occurred_at!=at or movement.journal_id!=p['bank_journal']:
            raise ValueError('Google itemised bank evidence conflict')
        _journal(p['bank_journal'],event.key,at,lines)
    elif any(p[k] is not None for k in ('movement','statement','bank_journal')):
        raise ValueError('Zero payout must not create a bank movement')
    items=list(DomainEvent.objects.filter(pk__in=p['items'],kind=ORDER))
    if len(items)!=len(p['items']) or len(items)!=len(p['submitted']) or sum(x.payload['net_delta'] for x in items)!=p['net_kobo']:
        raise ValueError('Google batch totals or item inventory changed')
    if sorted((x.payload['order'],x.payload['snapshot']) for x in items)!=sorted((x['order'],x['snapshot']) for x in p['submitted']):
        raise ValueError('Google batch order totals changed')
    if any(x.payload['batch']!=event.key for x in items):raise ValueError('Google batch item reference conflict')
    return p


def _order_lines(order, prior, current, recognized, at):
    from .google_promotion_r45 import funded_for
    from .google_itemised_promotion_r47 import discount_lines
    lines,target,net=order_lines(prior,current,recognized,order.service_start,order.service_end,at)
    quote=funded_for(order)
    extra,_=discount_lines(quote.payload if quote else None,prior,current)
    return lines+extra,target,net


def history(order):
    """Recompute prior posted itemisation and earned service from exact journals."""
    rows=list(DomainEvent.objects.filter(kind__in=(ORDER,EARNED),payload__order=order.pk).order_by('pk')[:2001])
    if len(rows)>2000:raise ValueError('Google order history requires bounded review')
    from .google_itemised_legacy_r47 import baseline
    prior,recognized,last,last_event=baseline(order)
    for ev in rows:
        p=ev.payload
        if any(p.get(k)!=v for k,v in _identity(order).items()):raise ValueError('Google historical order identity changed')
        at=_time(p['at'])
        if last is not None and at<last:raise ValueError('Google accounting dates regressed')
        if ev.kind==ORDER:
            if p['prior']!=prior or p['recognized_before']!=recognized:raise ValueError('Google itemised history chain conflict')
            event_at=_time(p['provider_at'])
            if last_event is not None and event_at<last_event or event_at>at:raise ValueError('Google provider chronology conflict')
            batch=DomainEvent.objects.get(key=p['batch'],kind=BATCH); bp=_batch_identity(batch)
            if ev.pk not in bp['items'] or at!=_time(bp['at']) or ev.key!=f'{batch.key}:{order.pk}':raise ValueError('Google order missing from reviewed batch')
            source=DomainEvent.objects.get(pk=p['provider_evidence'],kind='finance.google_order_tax_evidence_r45')
            _verify_source(source,order,p['snapshot'],event_at)
            lines,target,net=_order_lines(order,prior,p['snapshot'],recognized,at)
            if (target,net)!=(p['recognized_after'],p['net_delta']):raise ValueError('Google historical financial totals changed')
            _journal(p['journal'],ev.key,at,lines)
            prior=snapshot(p['snapshot']);recognized=target;last_event=event_at
        else:
            if prior is None or p['recognized_before']!=recognized:raise ValueError('Google earned history chain conflict')
            target=earned_amount(retained(prior),order.service_start,order.service_end,at)
            delta=target-recognized
            if delta<=0 or target!=p['recognized_after'] or ev.key!=f'google-itemised-earned:{order.pk}:{target}:{digest(prior)[:16]}':raise ValueError('Google earned evidence conflict')
            _journal(p['journal'],ev.key,at,[('deferred_revenue',delta,0),('subscription_revenue',0,delta)])
            recognized=target
        last=at
    return prior,recognized,last,last_event


def _verify_source(event,order,amounts,event_at):
    p=event.payload
    if (event.key!='google-tax-evidence:'+digest(p) or p['order']!=order.pk or p['order_id']!=order.order_id or _time(p['event_at'])!=event_at or p['state'] not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED') or
        (p['customer_total_kobo'],p['customer_tax_kobo'],p['customer_refund_kobo'],p['customer_refund_tax_kobo'],p['developer_net_kobo'])!=(amounts['gross_kobo'],amounts['tax_kobo'],amounts['refund_kobo'],amounts['refund_tax_kobo'],amounts['net_kobo'])):
        raise ValueError('Google itemised provider evidence changed or is incomplete')


def _current_evidence(order,amounts,at):
    from .google_tax_evidence_r45 import KIND
    from .google_price_evidence_r34 import price_authorized
    if (order.purchase.receipt.sandbox or order.purchase.receipt.provider!='google' or order.state not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED') or not price_authorized(order) or order.event_at>at or order.reconciled_at is None or order.reconciled_at<timezone.now()-timedelta(hours=24) or (order.reconciliation_attempt_at and order.reconciled_at<order.reconciliation_attempt_at)):
        raise ValueError('Fresh verified funded Google order required')
    if not GoogleSettlementAllocationM01.objects.filter(order=order).exists() and JournalEntry.objects.filter(reference=f'google-order:{order.pk}').exists():
        raise ValueError('Unlinked legacy receipt journal')
    # Promotional budget discount gross-up and reversals are still handled by
    # the legacy promotion path. Do not book their journals twice or omit them.
    from .google_promotion_r45 import funded_for
    funded_for(order)  # verifies immutable promotion reservation and order binding
    event=DomainEvent.objects.get(kind=KIND,payload__order=order.pk,payload__event_at=order.event_at.isoformat(),payload__state=order.state)
    _verify_source(event,order,amounts,order.event_at)
    p=event.payload
    if (p['order_id']!=order.order_id or p['customer_total_kobo']!=order.amount_kobo or p['customer_tax_kobo']!=order.tax_kobo or p['customer_refund_kobo']!=order.refund_kobo or p['developer_net_kobo']!=order.developer_net_kobo or (amounts['gross_kobo'],amounts['tax_kobo'],amounts['refund_kobo'],amounts['refund_tax_kobo'],amounts['net_kobo'])!=(order.amount_kobo,order.tax_kobo,order.refund_kobo,p['customer_refund_tax_kobo'],order.developer_net_kobo)):
        raise ValueError('Itemised report disagrees with exact current provider order and tax history')
    return event


@transaction.atomic
def allocate(actor,reference,at,statement_id,evidence,items):
    """Post a reviewed same-currency payout; positive, negative or zero."""
    from .business_m09 import owner
    owner(actor);_gate();_lock()
    if at is None:raise ValueError('Google payout date required')
    check(actor,reference,at,evidence);source_evidence(evidence)
    if not isinstance(reference,str) or not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,100}',reference):raise ValueError('Stable Google provider payout reference required')
    if type(items) is not list or not 1<=len(items)<=500:raise ValueError('Bounded itemised Google orders required')
    submitted={}
    for item in items:
        if type(item) is not dict or set(item)!= {'order','snapshot'} or type(item['order']) is not int or item['order']<=0 or item['order'] in submitted:raise ValueError('Unique local order IDs required')
        submitted[item['order']]=snapshot(item['snapshot'])
    key='google-itemised-batch:'+digest(reference)
    request={'reference':reference,'at':_iso(at),'statement':statement_id,'evidence':evidence,'submitted':[{'order':i,'snapshot':v} for i,v in sorted(submitted.items())]}
    old=DomainEvent.objects.filter(key=key).first()
    if old:
        p=_batch_identity(old)
        if any(p[k]!=v for k,v in request.items()):raise ValueError('Provider payout reference already posted with different evidence')
        events=list(DomainEvent.objects.filter(pk__in=p['items'],kind=ORDER).order_by('pk'))
        if len(events)!=len(submitted) or {x.payload['order'] for x in events}!=set(submitted) or sum(x.payload['net_delta'] for x in events)!=p['net_kobo']:raise ValueError('Google batch item inventory conflict')
        for ev in events:history(GoogleOrderM01.objects.get(pk=ev.payload['order']))
        return old
    if DomainEvent.objects.filter(kind='finance.google_earnings_staged_r47',payload__evidence=evidence).exists() and DomainEvent.objects.filter(kind=BATCH,payload__evidence=evidence).exists():raise ValueError('Report already used by another itemised payout')
    if statement_id is not None:
        if type(statement_id) is not int or statement_id<=0:raise ValueError('Bank statement ID required for nonzero payout')
        line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
        check(actor,line.bank_reference,line.occurred_at,evidence)
        if line.occurred_at!=at or line.signed_kobo==0 or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Unmatched actual signed bank movement required')
        actual=line.signed_kobo
    else:line=None;actual=0
    orders=list(GoogleOrderM01.objects.select_for_update().select_related('purchase__receipt').filter(pk__in=submitted).order_by('pk'))
    if len(orders)!=len(submitted):raise ValueError('Unknown Google order')
    prepared=[];total=0
    for order in orders:
        amounts=submitted[order.pk];source=_current_evidence(order,amounts,at)
        previous,recognized,last,last_event=history(order)
        if last is not None and last>at or last_event is not None and last_event>order.event_at:raise ValueError('Google batch chronology conflicts with prior posting')
        lines,target,net=_order_lines(order,previous,amounts,recognized,at)
        prepared.append((order,source,previous,recognized,lines,target,net));total+=net
    posting=bank_lines(total,actual)
    event_ids=[]
    for order,source,previous,recognized,lines,target,net in prepared:
        ref=f'{key}:{order.pk}'
        journal=post_journal(reference=ref,occurred_at=at,description='Itemised Google order and retained service adjustment',lines=lines)
        event_ids.append(record_event(key=ref,kind=ORDER,payload={**_identity(order),'at':_iso(at),'provider_at':_iso(order.event_at),'provider_evidence':source.pk,'batch':key,'prior':previous,'snapshot':submitted[order.pk],'recognized_before':recognized,'recognized_after':target,'net_delta':net,'journal':journal.pk}).pk)
    bank_journal=movement=None
    if posting:
        bank_journal=post_journal(reference=key,occurred_at=at,description='Evidence-reviewed signed Google payout',lines=posting)
        movement=BankMovement055m.objects.create(statement=line,journal=bank_journal,kind=MOVEMENT,evidence_sha256=evidence,reviewed_by=actor)
    result=record_event(key=key,kind=BATCH,payload={**request,'items':event_ids,'net_kobo':total,'bank_kobo':actual,'bank_journal':bank_journal.pk if bank_journal else None,'movement':movement.pk if movement else None,'actor':str(actor.pk),'reward_review_required':True})
    for order in orders:history(order)
    return result


@transaction.atomic
def recognize_one(order_id,now=None):
    _gate();_lock();now=now or timezone.now()
    order=GoogleOrderM01.objects.select_for_update().get(pk=order_id)
    prior,recognized,last,_=history(order)
    if prior is None or last>now:raise ValueError('Invalid Google recognition date')
    if prior['refund_kobo']!=order.refund_kobo or prior['tax_kobo']!=order.tax_kobo or prior['net_kobo']!=order.developer_net_kobo or order.state not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED'):
        raise ValueError('Unposted Google provider adjustment requires report review')
    target=earned_amount(retained(prior),order.service_start,order.service_end,now)
    if target<=recognized:return 0
    delta=target-recognized;key=f'google-itemised-earned:{order.pk}:{target}:{digest(prior)[:16]}'
    journal=post_journal(reference=key,occurred_at=now,description='Earned retained itemised Google service',lines=[('deferred_revenue',delta,0),('subscription_revenue',0,delta)])
    record_event(key=key,kind=EARNED,payload={**_identity(order),'at':_iso(now),'recognized_before':recognized,'recognized_after':target,'journal':journal.pk})
    return delta


def recognize(limit=30):
    _gate()
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('Bounded itemised recognition required')
    from .worker_run056y import checkpoint
    from .commerce_recovery_cases_m01 import observe
    from django.core.exceptions import ObjectDoesNotExist
    cursor,_=CommerceScanCursorM01.objects.get_or_create(name='google-itemised-earned-r46')
    last=cursor.window_start
    rows=list(DomainEvent.objects.filter(kind=ORDER,pk__gt=last).order_by('pk')[:limit])
    result={'recognized_kobo':0,'review':0}
    now=timezone.now().replace(hour=0,minute=0,second=0,microsecond=0)
    for row in rows:
        checkpoint()
        try:
            order=GoogleOrderM01.objects.get(pk=row.payload['order'])
            # Initial payout or latest adjustment may be later than midnight.
            prior,_,date,_=history(order)
            if date and date<=now:result['recognized_kobo']+=recognize_one(order.pk,now)
        except (ValueError,TypeError,KeyError,ObjectDoesNotExist):
            observe('google','itemised_recognition_review',str(row.pk));result['review']+=1
    new=rows[-1].pk if len(rows)==limit else 0
    if not CommerceScanCursorM01.objects.filter(pk=cursor.pk,window_start=last).update(window_start=new,updated_at=timezone.now()):raise ValueError('Google itemised recognition cursor changed')
    return result
