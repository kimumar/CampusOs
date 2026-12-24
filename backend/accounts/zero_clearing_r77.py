"""Direct, subscription and M15 provider clearing. No artificial bank records.
Each zero-payout allocation has distinct reviewed evidence and a balanced clearing journal.
"""
from types import SimpleNamespace
from django.db import transaction
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, JournalEntry, BankMovement055m
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.services import record_event, post_journal
from .commercial_collection_m15 import gate, lock
from . import campaign_finance_r65 as finance, campaigns_r64 as campaigns
from .campaign_settlement_r67 import BATCH, parse_allocations
from .campaign_deductions_r68 import parse, plan, validate as validate_deductions
from .campaign_checkout_r66 import settlement_data
from .campaign_settlement_rules_r67 import allocation
from .campaign_finance_rules_r65 import project
from .campaign_provider_batch_r68 import readback
from .netted_rules_r73 import review_link
from .zero_clearing_rules_r77 import verify


def key(provider_id):
    return f'r77-zero-clearing:{provider_id}'


def validate_zero(batch):
    p=batch.payload;s=p['provider_batch'];at=parse_datetime(p['occurred_at']);base=key(s['id'])
    source_evidence(p['evidence'])
    if p.get('zero_clearing') is not True or not at or batch.key!=base or p.get('movement') is not None or p.get('subscription_settlement') or p.get('reviewed_deductions') is not True or JournalEntry.objects.filter(reference=base).exists() or DomainEvent.objects.filter(kind=BATCH,payload__provider_batch__id=s['id']).exclude(pk=batch.pk).exists():
        raise ValueError('Invalid non-bank clearing identity')
    rows=list(DomainEvent.objects.filter(kind=finance.POSTING,payload__batch=batch.pk));alloc=p['allocations'];ded=p['reversals']
    if len({a['campaign'] for a in alloc})!=len(alloc) or len({a['case'] for a in ded})!=len(ded) or len({p['evidence']}|{a['evidence'] for a in ded})!=len(ded)+1 or len(rows)!=sum(a.get('route','direct')=='direct' for a in alloc)+len(ded):raise ValueError('Duplicate or incomplete zero allocation')
    from .mixed_paystack_r72 import validate_zero_subscriptions
    from .netted_cases_r73 import KIND, subscription_case, check_reversal
    from cwic.models import ProviderCase055l, PaymentReversal055k
    netted=p.get('netted',[])
    if any(x['route'] not in ('subscription','m15') for x in netted) or len({x['case'] for x in ded+netted})!=len(ded+netted) or len({p['evidence']}|{x['evidence'] for x in ded+netted})!=1+len(ded+netted):raise ValueError('Invalid zero case scope or reused evidence')
    receipts=validate_zero_subscriptions(batch,at)
    from .grouped_m15_r72 import validate_zero_allocation
    from .commercial_advance_r66 import ADVANCE
    expected_advances=set()
    for a in alloc:
        if a.get('route')=='m15':
            e,v=validate_zero_allocation(batch,a);expected_advances.add(e.pk);receipts.append(v);continue
        invoice=finance.contract(a['campaign']);c=campaigns.latest('campaign',a['campaign'])
        if not invoice or invoice.pk!=a['invoice'] or not c or c.payload.get('agreement') or a.get('route','direct')!='direct' or a['prior']!=0:raise ValueError('Direct whole receipt required')
        v=settlement_data(invoice);receipts.append(v);n=a['gross'];fee=a['fee']
        if v['gross_kobo']!=n or v['provider_id']!=a['provider_id'] or allocation(n,v['fee_kobo'],0,n)!=fee or parse_datetime(v['paid_at'])>at:raise ValueError('Zero receipt mismatch')
        e=next((r for r in rows if r.payload['campaign']==a['campaign'] and r.payload['operation']=='provider_allocate'),None)
        k=finance.PREFIX+a['campaign']+':'+base
        if not e or e.key!=k or any(e.payload.get(f)!=value for f,value in {'invoice':invoice.pk,'amount_kobo':n,'bucket':fee,'evidence':p['evidence'],'movement':None,'occurred_at':p['occurred_at']}.items()):raise ValueError('Zero receipt posting mismatch')
        earlier=DomainEvent.objects.filter(kind=finance.POSTING,payload__campaign=a['campaign'],pk__lt=e.pk)
        if earlier.filter(payload__operation__in=('receive','provider_receive','provider_allocate')).exists():raise ValueError('Receipt previously allocated')
        j=JournalEntry.objects.get(pk=e.payload['journal']);expected=[('provider_clearing',n-fee,0),('deferred_revenue',0,n)]+([('processing_expense',fee,0)] if fee else [])
        if j.reference!=k or j.occurred_at!=at or BankMovement055m.objects.filter(journal=j).exists() or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expected):raise ValueError('Non-bank receipt journal mismatch')
    if expected_advances!=set(DomainEvent.objects.filter(kind=ADVANCE,payload__batch=batch.pk).values_list('pk',flat=True)):raise ValueError('Orphan zero M15 receipt')
    validate_deductions(batch,rows,at)
    for e in rows:
        if BankMovement055m.objects.filter(journal_id=e.payload['journal']).exists():raise ValueError('Zero clearing cannot have bank movement')
    context=SimpleNamespace(occurred_at=at,bank_reference=base)
    expected=set();expected_m15=set();expected_returns=set();expected_refunds=set()
    from .commercial_reversal_r68 import KIND as M15
    from .models import CommercialAgreementM15
    from .zero_m15_r79 import validate as validate_m15
    for item in netted:
        case=ProviderCase055l.objects.get(pk=item['case']);source_evidence(item['evidence'])
        if case.status!='recorded' or not case.snapshot.get('final_review') or case.snapshot.get('linked_dispute') or item['amount']>case.snapshot['amount_kobo'] or item['provider_link']!=review_link(case.kind,int(case.provider_id),s['id'],item['amount']) or item['amount']!=item.get('requested_amount',case.snapshot['amount_kobo']):raise ValueError('Zero subscription case identity mismatch')
        if item['route']=='m15':
            row=DomainEvent.objects.get(kind=M15,payload__case=case.pk,payload__batch=batch.pk);expected_m15.add(row.pk)
            validate_m15(row,CommercialAgreementM15.objects.get(pk=item['agreement']));expected_returns.update(x['source'] for x in row.payload['parts'] if x['kind']=='return');expected_refunds.update(x['source'] for x in row.payload['parts'] if x['kind']=='refund');continue
        row=DomainEvent.objects.get(kind=KIND,payload__case=case.pk,payload__batch=batch.pk);expected.add(row.pk)
        rev=PaymentReversal055k.objects.get(pk=row.payload['reversal'],payment_id=item['payment'])
        if subscription_case(case,locked=False).pk!=rev.payment_id or row.payload!={'batch':batch.pk,'case':case.pk,'reversal':rev.pk,'evidence':item['evidence'],'amount':item['amount']} or row.key!=f'r73-netted-subscription:{case.pk}'+(f':{batch.pk}' if 'requested_amount' in item else ''):raise ValueError('Zero subscription reversal binding mismatch')
        check_reversal(case,rev,context,existing=row.pk,amount=item['amount'])
    if expected!=set(DomainEvent.objects.filter(kind=KIND,payload__batch=batch.pk).values_list('pk',flat=True)):raise ValueError('Unbound zero subscription case')
    if expected_m15!=set(DomainEvent.objects.filter(kind=M15,payload__batch=batch.pk).values_list('pk',flat=True)):raise ValueError('Unbound zero M15 case')
    from .commercial_advance_r66 import RETURN
    if expected_returns!=set(DomainEvent.objects.filter(kind=RETURN,payload__zero_batch=batch.pk).values_list('pk',flat=True)):raise ValueError('Orphan zero M15 return')
    from .models import CommercialRefundM15
    if expected_refunds!=set(CommercialRefundM15.objects.filter(zero_batch=batch).values_list('pk',flat=True)):raise ValueError('Orphan zero M15 refund')
    verify(s,receipts,[a['provider_link'] for a in ded+netted])
    return None


@transaction.atomic
def settle_zero(actor,provider_id,digest,raw,deductions,occurred_at,attested,*,include_subscriptions=False,netted_cases=""):
    gate(actor);lock()
    if attested is not True:raise ValueError('Independent provider report review required')
    base=key(provider_id);check(actor,base,occurred_at,digest)
    from .netted_rules_r73 import parse as parse_netted
    from .netted_cases_r73 import request_fields,plan as plan_netted,post_subscription_case
    from cwic.models import ProviderCase055l
    requested=parse_allocations(raw,allow_empty=include_subscriptions is True);req=parse(deductions);requested_netted=parse_netted(netted_cases)
    if type(include_subscriptions) is not bool or any(x['route'] not in ('subscription','m15') for x in requested_netted) or not (req or requested_netted):raise ValueError('Explicit final reviewed deductions required')
    old=DomainEvent.objects.filter(key=base,kind=BATCH).first()
    if old:
        p=old.payload
        if p['evidence']!=digest or parse_datetime(p['occurred_at'])!=occurred_at or [(a['campaign'],a['gross']) for a in p['allocations']]!=requested or [(a['case'],a['fee_part'],a['evidence'],*([a['requested_amount']] if 'requested_amount' in a else [])) for a in p['reversals']]!=req:raise ValueError('Conflicting zero clearing replay')
        if p.get('include_subscriptions',False)!=include_subscriptions or [request_fields(x) for x in p.get('netted',[])]!=requested_netted:raise ValueError('Conflicting zero subscription replay')
        validate_zero(old);return old
    if DomainEvent.objects.filter(kind=BATCH,payload__provider_batch__id=provider_id).exists():raise ValueError('Provider batch already allocated')
    finance.evidence(digest);snap=readback(provider_id,allow_deductions=True,allow_subscriptions=include_subscriptions,occurred_at=occurred_at)
    from .grouped_m15_r72 import plan_allocation,post_zero_allocation
    context=SimpleNamespace(occurred_at=occurred_at,bank_reference=base)
    receipts=[];alloc=[];journals=[];m15_alloc=[]
    for identity,n in requested:
        c=campaigns.latest('campaign',identity)
        if c and c.payload.get('agreement'):
            a,v=plan_allocation(identity,n,context,provider_id);alloc.append(a);m15_alloc.append(a);receipts.append(v);continue
        invoice=finance.contract(identity)
        if not c or not invoice or c.payload.get('agreement') or c.payload['state'] not in ('approved','paused','closed','rejected'):raise ValueError('Direct commercial invoices only')
        v=settlement_data(invoice);current,ops,last=finance.reconcile(invoice)
        if current['collected'] or n!=v['gross_kobo'] or occurred_at<last or occurred_at<parse_datetime(v['paid_at']) or any(op not in ('tax_assess','tax_pay','direct_cost') for op,_,_ in ops):raise ValueError('Whole unallocated receipt with exact chronology required')
        f=allocation(n,v['fee_kobo'],0,n);receipts.append(v)
        alloc.append({'campaign':identity,'invoice':invoice.pk,'provider_id':v['provider_id'],'prior':0,'gross':n,'fee':f})
        journals.append(list(project(invoice.payload['total_kobo'],invoice.payload['prize_kobo'],ops+[('provider_allocate',n,f)]))[-1][1])
    # The context is a provider report, not a BankStatementLine or BankMovement.
    context=SimpleNamespace(occurred_at=occurred_at,bank_reference=base)
    from .mixed_paystack_r72 import plan_subscriptions,post_zero_subscriptions
    subscriptions=plan_subscriptions(snap,receipts,context,nonbank=True) if include_subscriptions else []
    plans=plan(actor,req,context,{a['campaign']:('provider_allocate',a['gross'],a['fee']) for a in alloc if a.get('route','direct')=='direct'},digest)
    reversals=[]
    for a,_,case in plans:
        a['provider_link']=review_link(case.kind,int(case.provider_id),provider_id,a['amount']);reversals.append(a)
    netted=plan_netted(netted_cases,context,digest,{a['campaign']:a for a in alloc},snap,reversals)
    from .zero_m15_r79 import plan_supported,post as post_m15
    m15_agreements={x['agreement']:plan_supported(x,occurred_at) for x in netted if x['route']=='m15'}
    verify(snap,receipts+subscriptions,[a['provider_link'] for a in reversals+netted])
    b=record_event(key=base,kind=BATCH,payload={'zero_clearing':True,'movement':None,'occurred_at':occurred_at.isoformat(),'evidence':digest,'allocations':alloc,'reversals':reversals,'provider_batch':snap,'reviewed_deductions':True,'actor':str(actor.pk),**({'include_subscriptions':True,'zero_subscription_receipts':subscriptions} if include_subscriptions else {}),**({'netted':netted} if netted else {})})
    if subscriptions:post_zero_subscriptions(actor,b,subscriptions,occurred_at)
    def post(a,op,n,bucket,k,lines,ev,extra):
        j=post_journal(reference=k,occurred_at=occurred_at,description='Reviewed zero payout provider clearing allocation',lines=lines)
        record_event(key=k,kind=finance.POSTING,payload={'campaign':a['campaign'],'invoice':a['invoice'],'operation':op,'amount_kobo':n,'bucket':bucket,'evidence':ev,'journal':j.pk,'movement':None,'batch':b.pk,'winner':None,'occurred_at':occurred_at.isoformat(),'reason':'Reviewed non-bank provider clearing','actor':str(actor.pk),**extra})
    for a in m15_alloc:post_zero_allocation(actor,b,a)
    for a,lines in zip([x for x in alloc if x.get('route','direct')=='direct'],journals):post(a,'provider_allocate',a['gross'],a['fee'],finance.PREFIX+a['campaign']+':'+base,lines,digest,{})
    for a,lines,case in plans:
        post(a,'provider_refund_allocate',a['amount'],a['fee_part'],finance.PREFIX+a['campaign']+':deduction:'+str(case.pk)+(f':{b.pk}' if 'requested_amount' in a else ''),lines,a['evidence'],{'provider_case':case.pk,**({'requested_amount':a['requested_amount']} if 'requested_amount' in a else {})})
        case.status='recorded';case.save(update_fields=['status','updated_at'])
    for item in netted:
        if item['route']=='m15':post_m15(actor,b,item)
        else:post_subscription_case(actor,b,context,item,ProviderCase055l.objects.get(pk=item['case']))
    validate_zero(b)
    from .commercial_advance_r66 import state
    from .models import CommercialAgreementM15
    for agreement in m15_agreements.values():state(agreement)
    for a in m15_alloc:state(CommercialAgreementM15.objects.get(pk=a['invoice']))
    for identity in {a['campaign'] for a in alloc+reversals if a.get('route','direct')=='direct'}:finance.reconcile(finance.contract(identity))
    return b
