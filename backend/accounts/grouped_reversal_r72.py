"""Reviewed single provider case split over original M15 tranches, one real debit.
Unearned parts return deferred revenue; earned parts reverse the original commission.
The signed case and each exact journal are revalidated by all financial consumers.
"""
from django.db.models import Sum
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, BankStatementLine, BankMovement055m, JournalEntry, ProviderCase055l
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.services import post_journal,record_event
from .models import CommercialSettlementM15,CommercialRefundM15,RewardLedgerEntryM14
from .commercial_advance_r66 import advance_rows, state, RETURN,EARN
from .commercial_collection_rules_m15 import refund_lines
from .commercial_reversal_r68 import KIND
from .campaign_checkout_r66 import billing
from .campaign_reversals_r67 import _identity
from .grouped_reversal_rules_r72 import parse,exact_parts,clearing,bank_debit
from .split_case_rules_r74 import portion,remaining


def has_case_source(agreement,kind,source):
    for e in DomainEvent.objects.filter(kind=KIND,payload__agreement=agreement.pk):
        p=e.payload
        if any(x['kind']==kind and x['source']==source for x in p.get('parts',[])) or (p.get('kind')==kind and p.get('source')==source):return True
    return False


def _earned(agreement,advance):
    from .m15_receipt_r87 import earned_for
    return earned_for(agreement,advance)


def _available(agreement,advance):
    s=_earned(agreement,advance)
    if s:
        old=list(s.refunds.all());kind='refund'
        used=sum(x.amount_kobo for x in old)
    else:
        old=list(DomainEvent.objects.filter(kind=RETURN,payload__advance=advance.pk));kind='return'
        used=sum(x.payload['amount_kobo'] for x in old)
    if any(not has_case_source(agreement,kind,x.pk) for x in old):raise ValueError('Unlinked historical reversal requires review')
    return (s.amount_kobo if s else advance.payload['amount_kobo'])-used


def case_parts(case,exclude=None):
    rows=DomainEvent.objects.filter(kind=KIND,payload__case=case.pk).exclude(pk=exclude)
    return [(r.payload.get('batch') or r.key,sum(x['amount'] for x in r.payload['parts']) if 'parts' in r.payload else case.snapshot['amount_kobo']) for r in rows]


def settle_group(actor,c,agreement,case,statement_id,digest,raw,*,batch=None,movement=None,portion_amount=None,current=False):
    """Called from the existing atomic owner case settlement, under business lock."""
    parts=parse(raw);key=f'r68-m15-case:{case.pk}'
    if portion_amount is not None:
        if batch is None:raise ValueError('Split case requires independently read-back provider batch')
        key+=f':{batch.pk}'
    old=DomainEvent.objects.filter(kind=KIND,key=key).first()
    if old:
        if (old.payload.get('statement'),old.payload.get('evidence'),[(x['advance'],x['amount']) for x in old.payload.get('parts',[])])!=(statement_id,digest,parts):raise ValueError('Conflicting grouped reversal retry')
        return validate_group(old,agreement)
    previous=case_parts(case)
    if (case.status=='recorded')!=bool(previous) or case.status not in ('recorded','review'):raise ValueError('Case already recorded elsewhere')
    n=portion(case.snapshot['amount_kobo'],previous,portion_amount)
    if previous and portion_amount is None:raise ValueError('Explicit partial deduction required')
    if current:
        from .netted_cases_r73 import resolved_parts
        from .grouped_m15_r72 import validate_allocation
        if not batch or not movement:raise ValueError('Current deduction requires exact parent batch')
        item=next(x for x in batch.payload['netted'] if x['case']==case.pk)
        alloc=next(x for x in batch.payload['allocations'] if x.get('route')=='m15' and x['invoice']==agreement.pk)
        rows0=list(advance_rows(agreement))
        if not item.get('current') or len(rows0)!=1 or alloc['prior'] or alloc['gross']!=agreement.amount_kobo or resolved_parts(batch,item)!=[list(x) for x in parts] or agreement.settlements.exists():raise ValueError('Current deduction must use exact original unearned advance')
        validate_allocation(batch,movement,alloc,rows0)
    elif state(agreement)['received']!=agreement.amount_kobo:raise ValueError('Reconcile entire original receipt first')
    rows={e.pk:e for e in advance_rows(agreement).filter(payload__provider_reference=case.snapshot['reference'])}
    exact_parts(n,parts,{i:_available(agreement,e) for i,e in rows.items()})
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    if line.occurred_at<parse_datetime(case.snapshot['occurred_at']):raise ValueError('Reversal predates provider case')
    if batch is None and (line.signed_kobo!=-n or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists()):raise ValueError('Exact unmatched provider debit required')
    check(actor,line.bank_reference,line.occurred_at,digest)
    from .campaign_finance_r65 import evidence
    evidence(digest)
    if batch is None:
        j=post_journal(reference=f'r72-case-bank:{case.pk}',occurred_at=line.occurred_at,description='One reviewed provider case debit',lines=bank_debit(n))
        m=BankMovement055m.objects.create(statement=line,journal=j,kind='m15_case_batch_r72',evidence_sha256=digest,reviewed_by=actor)
    else:
        m=movement
        if not m or m.statement_id!=line.pk or m.kind!='campaign_batch_r67' or batch.payload['movement']!=m.pk:raise ValueError('Netted case bank binding mismatch')
    suffix=f':{batch.pk}' if portion_amount is not None else ''
    result=[]
    from .financial_core_m14 import reversal_receivable_amount,reverse_accrual
    for ident,amount in parts:
        a=rows[ident];s=_earned(agreement,a)
        from .m15_receipt_r87 import receipt_context
        if receipt_context(a).occurred_at>line.occurred_at:raise ValueError('Reversal predates original collection')
        if s:
            earned=DomainEvent.objects.get(kind=EARN,payload__settlement=s.pk)
            from .m15_refund_time_r86 import no_later_refund
            if JournalEntry.objects.get(pk=earned.payload['journal']).occurred_at>line.occurred_at or not no_later_refund(s,line.occurred_at):raise ValueError('Reversal predates recognition or prior refund')
            totals=s.refunds.aggregate(n=Sum('amount_kobo'),r=Sum('commission_reversed_kobo'));prior=totals['n'] or 0;prev=totals['r'] or 0
            ledger=RewardLedgerEntryM14.objects.filter(source_key=f'commercial-settlement:{s.pk}').first()
            preview=s.commission_kobo*(prior+amount)//s.amount_kobo-prev
            if s.commission_kobo and not ledger:raise ValueError('Original reward liability missing')
            paid=reversal_receivable_amount(ledger,preview) if ledger and preview else 0
            reverse,lines=refund_lines(s.amount_kobo,s.commission_kobo,prior,prev,amount,paid)
            journal=post_journal(reference=f'r72-case-part:{case.pk}:{ident}'+suffix,occurred_at=line.occurred_at,description='Reviewed earned M15 reversal allocation',lines=clearing(lines))
            refund=CommercialRefundM15.objects.create(settlement=s,movement=m,amount_kobo=amount,commission_reversed_kobo=reverse,provider_case=case)
            if reverse:reverse_accrual(ledger,reverse,f'commercial-refund:{refund.pk}','Verified grouped M15 refund; paid amount becomes receivable',existing_journal=journal)
            kind='refund';source=refund.pk
        else:
            from .zero_m15_r79 import return_time
            for ret in DomainEvent.objects.filter(kind=RETURN,payload__advance=ident):
                if return_time(ret,agreement)>line.occurred_at:raise ValueError('Return predates earlier return')
            journal=post_journal(reference=f'r72-case-part:{case.pk}:{ident}'+suffix,occurred_at=line.occurred_at,description='Reviewed unearned M15 reversal allocation',lines=clearing([('deferred_revenue',amount,0),('bank',0,amount)]))
            ret=record_event(key=f'r72-case-return:{case.pk}:{ident}'+suffix,kind=RETURN,payload={'agreement':agreement.pk,'advance':ident,'statement':line.pk,'movement':m.pk,'amount_kobo':amount,'evidence':digest,'actor':str(actor.pk),'case':case.pk,**({'split_batch':batch.pk} if portion_amount is not None else {})})
            kind='return';source=ret.pk
        result.append({'advance':ident,'amount':amount,'kind':kind,'source':source,'journal':journal.pk})
    case.status='recorded';case.save(update_fields=['status','updated_at'])
    row=record_event(key=key,kind=KIND,payload={'campaign':c.payload['identity'],'agreement':agreement.pk,'case':case.pk,'statement':line.pk,'movement':m.pk,'evidence':digest,'parts':result,'case_bound_refunds':True,**({'portion_amount':portion_amount} if portion_amount is not None else {}),**({'batch':batch.pk} if batch else {})})
    if batch is None:state(agreement)
    return validate_group(row,agreement)


def validate_group(row,agreement):
    if row.payload.get('zero_clearing'):
        from .zero_m15_r79 import validate
        from .zero_clearing_r77 import validate_zero
        from .campaign_settlement_r67 import BATCH
        validate_zero(DomainEvent.objects.get(pk=row.payload['batch'],kind=BATCH))
        return validate(row,agreement)
    p=row.payload;c,invoice=billing(p['campaign']);case=ProviderCase055l.objects.get(pk=p['case']);_identity(invoice,case,allow_opay=not p.get('batch'))
    if invoice.payload.get('route')!='m15' or invoice.pk!=agreement.pk or p['agreement']!=agreement.pk or case.status!='recorded' or row.key!=f'r68-m15-case:{case.pk}'+(f':{p["batch"]}' if 'portion_amount' in p else ''):raise ValueError('Grouped reversal case binding mismatch')
    source_evidence(p['evidence']);m=BankMovement055m.objects.select_related('statement','journal').get(pk=p['movement']);n=portion(case.snapshot['amount_kobo'],case_parts(case,exclude=row.pk),p.get('portion_amount'))
    if 'portion_amount' in p and not p.get('batch'):raise ValueError('Split case has no provider batch')
    suffix=f':{p["batch"]}' if 'portion_amount' in p else ''
    if case.snapshot.get('provider')=='opay':
        from .opay_grouped_r350 import RECEIPT
        if not DomainEvent.objects.filter(kind=RECEIPT,payload__campaign=p['campaign']).exists():raise ValueError('Grouped OPay original receipt required')
        from .opay_commercial_reversal_m51a import require_debit
        require_debit(invoice,case,m.statement,p['evidence'])
    if p.get('batch'):
        from .campaign_settlement_r67 import BATCH
        batch=DomainEvent.objects.get(pk=p['batch'],kind=BATCH)
        from .netted_cases_r73 import resolved_parts
        matches=[x for x in batch.payload.get('netted',[]) if x['case']==case.pk and x['route']=='m15']
        if len(matches)!=1 or matches[0]['agreement']!=agreement.pk or matches[0]['amount']!=n or matches[0].get('requested_amount')!=p.get('portion_amount') or matches[0]['evidence']!=p['evidence'] or resolved_parts(batch,matches[0])!=[[x['advance'],x['amount']] for x in p['parts']] or batch.payload['movement']!=m.pk or m.kind!='campaign_batch_r67' or m.statement_id!=p['statement'] or m.statement.occurred_at<parse_datetime(case.snapshot['occurred_at']):raise ValueError('Netted case allocation mismatch')
        from .mixed_paystack_r72 import validate_subscription
        from .campaign_settlement_rules_r67 import batch_lines
        from .provider_deduction_rules_r72 import exact_deductions
        bp=batch.payload;source_evidence(bp['evidence']);subs=validate_subscription(batch,m)
        deductions=bp.get('reversals',[])+bp.get('netted',[])
        exact_deductions(bp['provider_batch'],[x['provider_link'] for x in deductions])
        expected=batch_lines(m.statement.signed_kobo,[(x['campaign'],x['gross'],x['fee']) for x in bp['allocations']]+[(x['reference'],x['gross_kobo'],x['fee_kobo']) for x in subs],sum(x['amount'] for x in deductions))
        if m.evidence_sha256!=bp['evidence'] or m.journal.reference!=batch.key or m.journal.occurred_at!=m.statement.occurred_at or sorted(m.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expected):raise ValueError('Netted parent bank journal mismatch')
    elif m.kind!='m15_case_batch_r72' or m.statement_id!=p['statement'] or m.statement.signed_kobo!=-n or m.statement.occurred_at<parse_datetime(case.snapshot['occurred_at']) or m.evidence_sha256!=p['evidence'] or m.journal.reference!=f'r72-case-bank:{case.pk}' or m.journal.occurred_at!=m.statement.occurred_at or sorted(m.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(bank_debit(n)):raise ValueError('Grouped case bank journal mismatch')
    rows={e.pk:e for e in advance_rows(agreement).filter(payload__provider_reference=case.snapshot['reference'])}
    exact_parts(n,[(x['advance'],x['amount']) for x in p['parts']],{i:e.payload['amount_kobo'] for i,e in rows.items()})
    expected_refunds=set();expected_returns=set()
    for x in p['parts']:
        a=rows[x['advance']];amount=x['amount'];s=_earned(agreement,a)
        from .m15_receipt_r87 import receipt_context
        if receipt_context(a).occurred_at>m.statement.occurred_at:raise ValueError('Invalid reversal chronology')
        if x['kind']=='refund' and s:
            refund=CommercialRefundM15.objects.get(pk=x['source'],settlement=s,movement=m,amount_kobo=amount);expected_refunds.add(refund.pk)
            if refund.provider_case_id!=(case.pk if p.get('case_bound_refunds') else None):raise ValueError('Refund provider case binding mismatch')
            earned=DomainEvent.objects.get(kind=EARN,payload__settlement=s.pk)
            if JournalEntry.objects.get(pk=earned.payload['journal']).occurred_at>m.statement.occurred_at:raise ValueError('Reversal predates recognition')
            totals=s.refunds.filter(pk__lt=refund.pk).aggregate(n=Sum('amount_kobo'),r=Sum('commission_reversed_kobo'))
            ledger=RewardLedgerEntryM14.objects.filter(source_key=f'commercial-settlement:{s.pk}').first();rv=ledger.reversals.filter(source_key=f'commercial-refund:{refund.pk}').first() if ledger else None
            reverse,lines=refund_lines(s.amount_kobo,s.commission_kobo,totals['n'] or 0,totals['r'] or 0,amount,rv.receivable_kobo if rv else 0)
            if refund.commission_reversed_kobo!=reverse or bool(rv)!=bool(reverse) or (rv and (rv.amount_kobo!=reverse or rv.journal_entry_id!=x['journal'])):raise ValueError('Refund commission mismatch')
        elif x['kind']=='return':
            ret=DomainEvent.objects.get(pk=x['source'],kind=RETURN);expected_returns.add(ret.pk)
            if ret.key!=f'r72-case-return:{case.pk}:{a.pk}'+suffix or ret.payload.get('split_batch')!=(p.get('batch') if 'portion_amount' in p else None) or any(ret.payload.get(k)!=v for k,v in {'agreement':agreement.pk,'advance':a.pk,'statement':m.statement_id,'movement':m.pk,'amount_kobo':amount,'evidence':p['evidence'],'case':case.pk}.items()):raise ValueError('Return source mismatch')
            if s:
                earn=DomainEvent.objects.get(kind=EARN,payload__settlement=s.pk)
                if ret.pk>=earn.pk or m.statement.occurred_at>JournalEntry.objects.get(pk=earn.payload['journal']).occurred_at:raise ValueError('Unearned return must precede recognition')
            lines=[('deferred_revenue',amount,0),('bank',0,amount)]
        else:raise ValueError('Reversal kind conflicts with original advance')
        j=JournalEntry.objects.get(pk=x['journal'])
        if j.reference!=f'r72-case-part:{case.pk}:{a.pk}'+suffix or j.occurred_at!=m.statement.occurred_at or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(clearing(lines)):raise ValueError('Grouped reversal allocation journal mismatch')
    if expected_refunds!=set(CommercialRefundM15.objects.filter(movement=m,provider_case_id=case.pk if p.get('case_bound_refunds') else None,**({'settlement__agreement':agreement} if p.get('batch') else {})).values_list('pk',flat=True)) or expected_returns!=set(DomainEvent.objects.filter(kind=RETURN,payload__movement=m.pk,**({'payload__case':case.pk} if p.get('batch') else {})).values_list('pk',flat=True)):raise ValueError('Unbound reversal allocations')
    return row


def validated_part(agreement,kind,source,case_id=None):
    matches=[]
    for row in DomainEvent.objects.filter(kind=KIND,payload__agreement=agreement.pk,payload__parts__isnull=False):
        if case_id is not None and row.payload['case']!=case_id:continue
        for part in row.payload['parts']:
            if part['kind']==kind and part['source']==source:matches.append((row,part))
    if len(matches)!=1:raise ValueError('Missing or duplicate case attribution')
    row,part=matches[0];validate_group(row,agreement)
    return (None if row.payload.get('zero_clearing') else BankMovement055m.objects.get(pk=row.payload['movement'])),JournalEntry.objects.get(pk=part['journal'])
