"""Reviewed zero-payout deductions against existing bank-backed M15 advances.
No synthetic bank source. Earned tranches use existing refund and M14 reversal liabilities.
Uses the same case identity and remaining-capacity rules as grouped bank reversals.
"""
from django.utils.dateparse import parse_datetime
from django.db.models import Sum
from cwic.models import DomainEvent, JournalEntry, BankMovement055m, ProviderCase055l
from cwic.services import record_event, post_journal
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from .commercial_advance_r66 import RETURN, EARN, advance_rows
from .commercial_reversal_r68 import KIND
from .grouped_reversal_r72 import case_parts, _available, _earned
from .grouped_reversal_rules_r72 import exact_parts
from .split_case_rules_r74 import portion
from .campaign_checkout_r66 import billing
from .campaign_reversals_r67 import _identity
from .campaign_settlement_r67 import BATCH
from .models import CommercialAgreementM15, CommercialRefundM15, RewardLedgerEntryM14
from .commercial_collection_rules_m15 import refund_lines
from .grouped_reversal_rules_r72 import clearing
from .m15_refund_time_r86 import refund_time, no_later_refund
from .m15_receipt_r87 import receipt_context
from .netted_cases_r73 import resolved_parts


def lines(n):
    return [('deferred_revenue',n,0),('provider_clearing',0,n)]


def return_time(ret,agreement):
    if ret.payload.get('case') is not None:
        from .grouped_reversal_r72 import validated_part
        _,journal=validated_part(agreement,'return',ret.pk,ret.payload['case'])
        return journal.occurred_at
    return BankMovement055m.objects.get(pk=ret.payload['movement']).statement.occurred_at


def plan_supported(item,at):
    a=CommercialAgreementM15.objects.get(pk=item['agreement'])
    if item.get('current'):return a # plan_netted validated exact new whole allocation
    from .commercial_advance_r66 import state
    if state(a)['received']!=a.amount_kobo:raise ValueError('Reconcile the full original receipt first')
    rows={e.pk:e for e in advance_rows(a)}
    for ident,n in item['parts']:
        e=rows[ident]
        earned=_earned(a,e)
        if earned:
            recognition=DomainEvent.objects.get(kind=EARN,payload__settlement=earned.pk)
            if JournalEntry.objects.get(pk=recognition.payload['journal']).occurred_at>at or not no_later_refund(earned,at):raise ValueError('Zero payout predates recognition or an earlier refund')
        elif DomainEvent.objects.filter(kind=EARN,payload__advance=e.pk).exists():raise ValueError('Orphan recognition')
        if receipt_context(e).occurred_at>at or any(return_time(r,a)>at for r in DomainEvent.objects.filter(kind=RETURN,payload__advance=e.pk)):
            raise ValueError('Zero payout predates original collection or return')
    return a


def post(actor,batch,item):
    at=parse_datetime(batch.payload['occurred_at']);a=CommercialAgreementM15.objects.get(pk=item['agreement']);case=ProviderCase055l.objects.select_for_update().get(pk=item['case'])
    previous=case_parts(case);n=portion(case.snapshot['amount_kobo'],previous,item.get('requested_amount'))
    if n!=item['amount'] or (case.status=='recorded')!=bool(previous):raise ValueError('M15 case allocation changed')
    rows={e.pk:e for e in advance_rows(a).filter(payload__provider_reference=case.snapshot['reference'])}
    parts=resolved_parts(batch,item)
    exact_parts(n,parts,{i:_available(a,e) for i,e in rows.items()})
    check(actor,batch.key,at,item['evidence'])
    suffix=f':{batch.pk}' if 'requested_amount' in item else ''
    result=[]
    for ident,amount in parts:
        e=rows[ident]
        if receipt_context(e).occurred_at>at:raise ValueError('Reversal predates receipt')
        if any(return_time(r,a)>at for r in DomainEvent.objects.filter(kind=RETURN,payload__advance=e.pk)):raise ValueError('Reversal predates earlier return')
        settlement=_earned(a,e)
        ref=f'r72-case-part:{case.pk}:{ident}'+suffix
        if settlement:
            from .financial_core_m14 import reversal_receivable_amount,reverse_accrual
            recognition=DomainEvent.objects.get(kind=EARN,payload__settlement=settlement.pk)
            if JournalEntry.objects.get(pk=recognition.payload['journal']).occurred_at>at or not no_later_refund(settlement,at):raise ValueError('Zero payout predates recognition or previous refund')
            totals=settlement.refunds.aggregate(n=Sum('amount_kobo'),r=Sum('commission_reversed_kobo'))
            prior=totals['n'] or 0;previous_reward=totals['r'] or 0
            ledger=RewardLedgerEntryM14.objects.filter(source_key=f'commercial-settlement:{settlement.pk}').first()
            if settlement.commission_kobo and not ledger:raise ValueError('Original commission liability missing')
            preview=settlement.commission_kobo*(prior+amount)//settlement.amount_kobo-previous_reward
            paid=reversal_receivable_amount(ledger,preview) if ledger and preview else 0
            reverse,refund_journal=refund_lines(settlement.amount_kobo,settlement.commission_kobo,prior,previous_reward,amount,paid)
            j=post_journal(reference=ref,occurred_at=at,description='Reviewed zero-payout earned M15 reversal',lines=clearing(refund_journal))
            r=CommercialRefundM15.objects.create(settlement=settlement,zero_batch=batch,provider_case=case,amount_kobo=amount,commission_reversed_kobo=reverse)
            if reverse:reverse_accrual(ledger,reverse,f'commercial-refund:{r.pk}','Verified zero-payout M15 refund; paid amount becomes receivable',existing_journal=j)
            result.append({'advance':ident,'amount':amount,'kind':'refund','source':r.pk,'journal':j.pk})
        else:
            j=post_journal(reference=ref,occurred_at=at,description='Reviewed zero-payout unearned M15 return',lines=lines(amount))
            ret=record_event(key=f'r72-case-return:{case.pk}:{ident}'+suffix,kind=RETURN,payload={'agreement':a.pk,'advance':ident,'statement':None,'movement':None,'amount_kobo':amount,'evidence':item['evidence'],'actor':str(actor.pk),'case':case.pk,'zero_batch':batch.pk,**({'split_batch':batch.pk} if suffix else {})})
            result.append({'advance':ident,'amount':amount,'kind':'return','source':ret.pk,'journal':j.pk})
    case.status='recorded';case.save(update_fields=['status','updated_at'])
    return record_event(key=f'r68-m15-case:{case.pk}'+suffix,kind=KIND,payload={'campaign':item['campaign'],'agreement':a.pk,'case':case.pk,'statement':None,'movement':None,'evidence':item['evidence'],'parts':result,'case_bound_refunds':True,'batch':batch.pk,'zero_clearing':True,**({'portion_amount':item['requested_amount']} if suffix else {})})


def validate(row,a):
    p=row.payload;batch=DomainEvent.objects.get(pk=p['batch'],kind=BATCH);b=batch.payload;case=ProviderCase055l.objects.get(pk=p['case']);_,invoice=billing(p['campaign']);_identity(invoice,case)
    source_evidence(p['evidence']);at=parse_datetime(b['occurred_at']);suffix=f':{batch.pk}' if 'portion_amount' in p else ''
    n=portion(case.snapshot['amount_kobo'],case_parts(case,exclude=row.pk),p.get('portion_amount'))
    items=[x for x in b.get('netted',[]) if x['case']==case.pk and x['route']=='m15']
    if p.get('zero_clearing') is not True or not b.get('zero_clearing') or b.get('movement') is not None or p.get('statement') is not None or p.get('movement') is not None or len(items)!=1 or invoice.payload.get('route')!='m15' or invoice.pk!=a.pk or p['agreement']!=a.pk or case.status!='recorded' or row.key!=f'r68-m15-case:{case.pk}'+suffix or at<parse_datetime(case.snapshot['occurred_at']):raise ValueError('Invalid zero M15 case binding')
    item=items[0]
    if item['agreement']!=a.pk or item['campaign']!=p['campaign'] or item['evidence']!=p['evidence'] or item['amount']!=n or item.get('requested_amount')!=p.get('portion_amount') or resolved_parts(batch,item)!=[[x['advance'],x['amount']] for x in p['parts']]:raise ValueError('Zero M15 allocation mismatch')
    rows={e.pk:e for e in advance_rows(a).filter(payload__provider_reference=case.snapshot['reference'])}
    exact_parts(n,resolved_parts(batch,item),{i:e.payload['amount_kobo'] for i,e in rows.items()});expected=set();expected_refunds=set()
    for x in p['parts']:
        e=rows[x['advance']];j=JournalEntry.objects.get(pk=x['journal']);amount=x['amount'];settlement=_earned(a,e)
        if receipt_context(e).occurred_at>at:raise ValueError('Zero refund conflicts with original advance')
        if x['kind']=='refund' and settlement:
            refund=CommercialRefundM15.objects.get(pk=x['source'],settlement=settlement,zero_batch=batch,provider_case=case,movement__isnull=True,amount_kobo=amount);expected_refunds.add(refund.pk)
            recognition=DomainEvent.objects.get(kind=EARN,payload__settlement=settlement.pk)
            if JournalEntry.objects.get(pk=recognition.payload['journal']).occurred_at>at or any(refund_time(r)>at for r in settlement.refunds.filter(pk__lt=refund.pk).select_related('zero_batch','movement__statement')):raise ValueError('Zero refund predates recognition or prior refund')
            totals=settlement.refunds.filter(pk__lt=refund.pk).aggregate(n=Sum('amount_kobo'),r=Sum('commission_reversed_kobo'))
            ledger=RewardLedgerEntryM14.objects.filter(source_key=f'commercial-settlement:{settlement.pk}').first();rv=ledger.reversals.filter(source_key=f'commercial-refund:{refund.pk}').first() if ledger else None
            reverse,rlines=refund_lines(settlement.amount_kobo,settlement.commission_kobo,totals['n'] or 0,totals['r'] or 0,amount,rv.receivable_kobo if rv else 0)
            if refund.commission_reversed_kobo!=reverse or bool(rv)!=bool(reverse) or (rv and (rv.amount_kobo!=reverse or rv.journal_entry_id!=j.pk)):raise ValueError('Zero refund commission mismatch')
            journal_lines=clearing(rlines)
        elif x['kind']=='return':
            ret=DomainEvent.objects.get(pk=x['source'],kind=RETURN);expected.add(ret.pk)
            fields={'agreement':a.pk,'advance':e.pk,'statement':None,'movement':None,'amount_kobo':amount,'evidence':p['evidence'],'case':case.pk,'zero_batch':batch.pk,'split_batch':batch.pk if suffix else None}
            if ret.key!=f'r72-case-return:{case.pk}:{e.pk}'+suffix or any(ret.payload.get(k)!=v for k,v in fields.items()):raise ValueError('Zero return event mismatch')
            earn=DomainEvent.objects.filter(kind=EARN,payload__advance=e.pk).first()
            if earn and (not settlement or ret.pk>=earn.pk or at>JournalEntry.objects.get(pk=earn.payload['journal']).occurred_at):raise ValueError('Unearned return must precede recognition')
            journal_lines=lines(amount)
        else:raise ValueError('Zero reversal kind conflicts with original advance')
        if j.reference!=f'r72-case-part:{case.pk}:{e.pk}'+suffix or j.occurred_at!=at or BankMovement055m.objects.filter(journal=j).exists() or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(journal_lines):raise ValueError('Zero return or refund journal mismatch')
    if expected!=set(DomainEvent.objects.filter(kind=RETURN,payload__zero_batch=batch.pk,payload__case=case.pk).values_list('pk',flat=True)):raise ValueError('Unbound zero return')
    if expected_refunds!=set(CommercialRefundM15.objects.filter(zero_batch=batch,provider_case=case,settlement__agreement=a).values_list('pk',flat=True)):raise ValueError('Unbound zero refund')
    return row
