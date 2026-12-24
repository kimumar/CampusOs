"""Owner-reviewed partial/grouped commercial settlement, one bank movement.
No provider transfer, new wallet or subscription receipt; shared ledger only.
"""
import re
from django.db import transaction
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, BankStatementLine, BankMovement055m, JournalEntry
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.services import post_journal, record_event
from .commercial_collection_m15 import gate,lock
from . import campaign_finance_r65 as finance, campaigns_r64 as campaigns
from .campaign_checkout_r66 import settlement_data
from .campaign_settlement_rules_r67 import allocation,batch_lines
from .campaign_finance_rules_r65 import project

BATCH='finance.campaign_batch_r67'


def parse_allocations(raw,*,allow_empty=False):
    if not isinstance(raw,str) or len(raw)>8000:raise ValueError('Invalid allocations')
    result=[]
    for row in raw.splitlines():
        if not row.strip():continue
        parts=row.split(',')
        if len(parts)!=2 or not re.fullmatch(r'[a-f0-9]{32}',parts[0].strip()) or not re.fullmatch(r'[1-9][0-9]{0,12}',parts[1].strip()):raise ValueError('Expected campaign ID,gross kobo')
        result.append((parts[0].strip(),int(parts[1].strip())))
    if (not result and not allow_empty) or len(result)>100 or len({i for i,_ in result})!=len(result):raise ValueError('Unique allocations required')
    return sorted(result)


def validate_batch(row):
    p=row.payload;source_evidence(p['evidence'])
    if p.get('zero_clearing'):
        from .zero_clearing_r77 import validate_zero
        return validate_zero(row)
    m=BankMovement055m.objects.select_related('statement','journal').get(pk=p['movement'])
    if p.get('sponsor_allocations') and not p.get('opay_report'):raise ValueError('Sponsorship allocation requires reviewed OPay report')
    if p.get('opay_report'):
        from .opay_grouped_r350 import validate_group
        validate_group(row,m)
    reversals=p.get('reversals',[]);netted=p.get('netted',[])
    if m.statement.signed_kobo<0 and (not p.get('provider_batch') or not (reversals or netted)):raise ValueError('Negative batch requires independently verified provider settlement and case deductions')
    if len({x['case'] for x in reversals+netted})!=len(reversals+netted) or len({p['evidence']}|{x['evidence'] for x in reversals+netted})!=1+len(reversals+netted):raise ValueError('Duplicate case or evidence')
    from .mixed_paystack_r72 import validate_subscription
    subs=validate_subscription(row,m)
    lines=batch_lines(m.statement.signed_kobo,[(x['campaign'],x['gross'],x['fee']) for x in p['allocations']]+[(x['reference'],x['gross_kobo'],x['fee_kobo']) for x in subs]+[(f"sponsor-{x['agreement']}",x['gross'],x['fee']) for x in p.get('sponsor_allocations',[])],sum(x['amount'] for x in reversals+netted))
    if row.key!=f'r67-campaign-batch:{m.statement_id}' or m.kind!='campaign_batch_r67' or m.evidence_sha256!=p['evidence'] or m.journal.reference!=row.key or m.journal.occurred_at!=m.statement.occurred_at or sorted(m.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(lines):raise ValueError('Batch bank evidence mismatch')
    from .commercial_advance_r66 import ADVANCE
    from .campaign_checkout_r66 import billing
    direct=[a for a in p['allocations'] if a.get('route','direct')=='direct']
    m15=[a for a in p['allocations'] if a.get('route')=='m15']
    entries=list(DomainEvent.objects.filter(kind=finance.POSTING,payload__batch=row.pk))
    advances=list(DomainEvent.objects.filter(kind=ADVANCE,payload__batch=row.pk))
    if len(entries)!=len(direct)+len(reversals) or len(advances)!=len(m15) or len(direct)+len(m15)!=len(p['allocations']):raise ValueError('Missing or extra batch allocations')
    for a in m15:
        from .grouped_m15_r72 import validate_allocation
        validate_allocation(row,m,a,advances)
    for a in direct:
        x=next((e for e in entries if e.payload['campaign']==a['campaign'] and e.payload['operation']=='provider_allocate'),None)
        if not x or x.payload['operation']!='provider_allocate' or x.payload['invoice']!=a['invoice'] or x.payload['amount_kobo']!=a['gross'] or x.payload['bucket']!=a['fee'] or x.payload['evidence']!=p['evidence'] or parse_datetime(x.payload['occurred_at'])!=m.statement.occurred_at or x.key!=finance.PREFIX+a['campaign']+':batch:'+str(m.statement_id):raise ValueError('Batch allocation identity mismatch')
        j=JournalEntry.objects.get(pk=x.payload['journal']);n=a['gross'];f=a['fee'];expected=[('provider_clearing',n-f,0),('deferred_revenue',0,n)]+([('processing_expense',f,0)] if f else [])
        if j.reference!=x.key or j.occurred_at!=m.statement.occurred_at or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expected):raise ValueError('Batch allocation journal mismatch')
        invoice=finance.contract(a['campaign'])
        if not invoice or invoice.pk!=a['invoice']:raise ValueError('Batch invoice binding mismatch')
        earlier=DomainEvent.objects.filter(kind=finance.POSTING,payload__campaign=a['campaign'],pk__lt=x.pk)
        if earlier.filter(payload__operation__in=('receive','provider_receive')).exists() or sum(e.payload['amount_kobo'] for e in earlier.filter(payload__operation='provider_allocate'))!=a['prior']:raise ValueError('Batch allocation history mismatch')
        provider=settlement_data(invoice,grouped_opay=bool(p.get('opay_report')))
        if provider['provider_id']!=a['provider_id'] or allocation(provider['gross_kobo'],provider['fee_kobo'],a['prior'],n)!=f or parse_datetime(provider['paid_at'])>m.statement.occurred_at:raise ValueError('Batch provider receipt mismatch')
    if reversals:
        from .campaign_deductions_r68 import validate
        validate(row,entries,m.statement.occurred_at)
    if netted:
        from .netted_cases_r73 import validate
        validate(row,m)
    if p.get('provider_batch'):
        from .campaign_provider_batch_r68 import match
        if DomainEvent.objects.filter(kind=BATCH,payload__provider_batch__id=p['provider_batch']['id']).exclude(pk=row.pk).exists():raise ValueError('Duplicate provider batch')
        match(p['provider_batch'],[settlement_data(billing(a['campaign'])[1]) for a in p['allocations']]+subs,m.statement.signed_kobo,deductions=[a['provider_link'] for a in reversals+netted])
        if any(a['prior'] or a['gross']!=settlement_data(billing(a['campaign'])[1])['gross_kobo'] for a in p['allocations']):raise ValueError('Provider batch allocation conflict')
    return m


@transaction.atomic
def settle(actor,statement_id,digest,raw,attested,*,provider_batch_id=None,deductions='',include_subscriptions=False,netted_cases='',reviewed_deductions=False,opay_report=None):
    gate(actor);lock()
    if opay_report is not None:
        from .opay_grouped_rules_r350 import require_grouped_contract
        require_grouped_contract()
        if provider_batch_id is not None or deductions or include_subscriptions or netted_cases or reviewed_deductions:raise ValueError('OPay positive reviewed collection only')
    if attested is not True:raise ValueError('Independent provider and bank review required')
    from .campaign_deductions_r68 import parse,plan
    from .netted_rules_r73 import parse as parse_netted,review_link
    from .netted_cases_r73 import request_fields
    requested_deductions=parse(deductions);requested_netted=parse_netted(netted_cases);requested=parse_allocations(raw,allow_empty=opay_report is not None or include_subscriptions is True or bool(provider_batch_id and (requested_deductions or requested_netted)))
    if any(len(x)==4 for x in requested_deductions) and (not reviewed_deductions or provider_batch_id is None):raise ValueError('Split deduction requires exact reviewed provider batch')
    if type(reviewed_deductions) is not bool or (requested_netted and (not reviewed_deductions or provider_batch_id is None)):raise ValueError('Explicit reviewed allocation and independent provider batch required')
    adjusted=bool(requested_deductions or requested_netted)
    if include_subscriptions is not False and (include_subscriptions is not True or provider_batch_id is None):raise ValueError('Mixed batch requires exact independently verified whole provider batch')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id);key=f'r67-campaign-batch:{line.pk}'
    if line.signed_kobo<0 and (not adjusted or provider_batch_id is None):raise ValueError('Negative batch requires independently verified provider settlement and exact case deductions')
    if not line.signed_kobo:raise ValueError('Zero payout requires separate non-bank reconciliation')
    old=DomainEvent.objects.filter(key=key,kind=BATCH).first()
    if opay_report is not None:
        from .opay_grouped_rules_r350 import normalize
        opay_report=normalize(opay_report,digest,requested,line.signed_kobo)
    if old:
        if old.payload.get('opay_report')!=opay_report:raise ValueError('Conflicting OPay settlement retry')
        if bool(old.payload.get('subscription_settlement'))!=include_subscriptions:raise ValueError('Conflicting subscription batch retry')
        if [(a['case'],a['fee_part'],a['evidence'],*([a['requested_amount']] if 'requested_amount' in a else [])) for a in old.payload.get('reversals',[])]!=requested_deductions or (old.payload.get('provider_batch') or {}).get('id')!=provider_batch_id or old.payload['evidence']!=digest or [(a['campaign'],a['gross']) for a in old.payload['allocations']]!=requested:raise ValueError('Conflicting settlement retry')
        if [request_fields(x) for x in old.payload.get('netted',[])]!=requested_netted or old.payload.get('reviewed_deductions',False)!=reviewed_deductions:raise ValueError('Conflicting reviewed deduction retry')
        validate_batch(old)
        from .grouped_m15_r72 import reconcile_campaign
        identities={i for i,_ in requested}|{a['campaign'] for a in old.payload.get('reversals',[])+old.payload.get('netted',[]) if a.get('campaign')}
        for identity in identities:
            reconcile_campaign(identity)
            from .business_acquisition_m26a import process_campaign_settlement_safely, reconcile_campaign_refund_safely
            process_campaign_settlement_safely(identity)
            reconcile_campaign_refund_safely(identity)
        return old
    check(actor,line.bank_reference,line.occurred_at,digest);finance.evidence(digest)
    from cwic.models import BankSettlement
    if BankSettlement.objects.filter(bank_reference=line.bank_reference).exists() or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Statement already allocated')
    sponsor_allocations=[]
    if opay_report is not None:
        from .opay_grouped_r350 import prepare
        opay_report,sponsor_allocations=prepare(line,opay_report,digest,requested,actor=actor)
    from .grouped_m15_r72 import plan_allocation,post_allocation,reconcile_campaign
    allocations=[];planned=[];receipts=[]
    for identity,gross in requested:
        c=campaigns.latest('campaign',identity)
        if c and c.payload.get('agreement'):
            a,receipt=plan_allocation(identity,gross,line,provider_batch_id,grouped_opay=opay_report is not None)
            allocations.append(a);planned.append(None);receipts.append(receipt);continue
        invoice=finance.contract(identity);c=campaigns.latest('campaign',identity)
        if not invoice or not c or c.payload.get('agreement') or c.payload['state'] not in ('approved','paused','closed','rejected'):raise ValueError('Approved direct invoice required')
        provider=settlement_data(invoice,grouped_opay=opay_report is not None);s,ops,last=finance.reconcile(invoice)
        if any(op not in ('provider_allocate','tax_assess','tax_pay','direct_cost') for op,_,_ in ops) or line.occurred_at<last or line.occurred_at<parse_datetime(provider['paid_at']):raise ValueError('Incompatible prior postings or chronology')
        receipts.append(provider)
        if provider_batch_id is not None and (s['collected'] or gross!=provider['gross_kobo']):raise ValueError('Independent provider batch requires whole previously unallocated receipts')
        fee=allocation(provider['gross_kobo'],provider['fee_kobo'],s['collected'],gross)
        _,lines=list(project(invoice.payload['total_kobo'],invoice.payload['prize_kobo'],ops+[('provider_allocate',gross,fee)]))[-1]
        allocations.append({'campaign':identity,'invoice':invoice.pk,'provider_id':provider['provider_id'],'prior':s['collected'],'gross':gross,'fee':fee});planned.append(lines)
    if opay_report is not None:
        from .opay_grouped_rules_r350 import require_allocation
        for item,a in zip((x for x in opay_report['items'] if 'campaign' in x),allocations):require_allocation(item,a['prior'],a['gross'],a['fee'])
    snapshot=None;subscriptions=[]
    if provider_batch_id is not None:
        from .campaign_provider_batch_r68 import readback,match
        if DomainEvent.objects.filter(kind=BATCH,payload__provider_batch__id=provider_batch_id).exists():raise ValueError('Provider batch already matched')
        if include_subscriptions:
            from .mixed_paystack_r72 import plan_subscriptions
            snapshot=readback(provider_batch_id,allow_subscriptions=True,allow_deductions=True,occurred_at=line.occurred_at) if adjusted else readback(provider_batch_id,allow_subscriptions=True,occurred_at=line.occurred_at)
            subscriptions=plan_subscriptions(snapshot,receipts,line)
            if not adjusted:match(snapshot,receipts+subscriptions,line.signed_kobo)
        else:
            snapshot=readback(provider_batch_id,allow_deductions=True,occurred_at=line.occurred_at) if adjusted else readback(provider_batch_id,occurred_at=line.occurred_at)
            if not adjusted:match(snapshot,receipts,line.signed_kobo)
    deduction_plans=plan(actor,requested_deductions,line,{a['campaign']:('provider_allocate',a['gross'],a['fee']) for a in allocations},digest)
    reversals=[a for a,_,_ in deduction_plans]
    from .netted_cases_r73 import plan as plan_netted,post as post_netted
    netted=plan_netted(netted_cases,line,digest,{a['campaign']:a for a in allocations},snapshot,reversals)
    if snapshot and (reversals or netted):
        from .provider_deduction_rules_r72 import link
        from .paystack_reconcile035 import get
        for a,_,case in deduction_plans:
            if reviewed_deductions:
                a['provider_link']=review_link(case.kind,int(case.provider_id),snapshot['id'],a['amount'])
            else:
                if case.kind!='refund':raise ValueError('Dispute settlement attribution requires reviewed provider report')
                a['provider_link']=link(get('refund/'+case.provider_id)['data'],int(case.provider_id),snapshot['id'],a['amount'])
        match(snapshot,receipts+subscriptions,line.signed_kobo,deductions=[a['provider_link'] for a in reversals+netted])
    lines=batch_lines(line.signed_kobo,[(a['campaign'],a['gross'],a['fee']) for a in allocations]+[(x['reference'],x['gross_kobo'],x['fee_kobo']) for x in subscriptions]+[(f"sponsor-{x['agreement']}",x['gross'],x['fee']) for x in sponsor_allocations],sum(a['amount'] for a in reversals+netted));j=post_journal(reference=key,occurred_at=line.occurred_at,description='Reviewed grouped commercial provider bank settlement',lines=lines)
    m=BankMovement055m.objects.create(statement=line,journal=j,kind='campaign_batch_r67',evidence_sha256=digest,reviewed_by=actor)
    subscription=None
    if subscriptions:
        from .mixed_paystack_r72 import post_subscriptions
        subscription=post_subscriptions(actor,m,digest,provider_batch_id,subscriptions)
    b=record_event(key=key,kind=BATCH,payload={'movement':m.pk,'evidence':digest,'allocations':allocations,'actor':str(actor.pk),**({'subscription_settlement':subscription.pk} if subscription else {}),**({'provider_batch':snapshot} if snapshot else {}),**({'opay_report':opay_report} if opay_report is not None else {}),**({'sponsor_allocations':sponsor_allocations} if sponsor_allocations else {}),**({'reversals':reversals} if reversals else {}),**({'netted':netted} if netted else {}),**({'reviewed_deductions':True} if reviewed_deductions else {})})
    if sponsor_allocations:
        from .opay_grouped_sponsor_r351 import post as post_sponsor
        for a in sponsor_allocations:post_sponsor(actor,b,m,a)
    for a,lines in zip(allocations,planned):
        if a.get('route')=='m15':
            post_allocation(actor,b,m,a);continue
        k=finance.PREFIX+a['campaign']+':batch:'+str(line.pk);j=post_journal(reference=k,occurred_at=line.occurred_at,description='Reviewed commercial provider allocation',lines=lines)
        record_event(key=k,kind=finance.POSTING,payload={'campaign':a['campaign'],'invoice':a['invoice'],'operation':'provider_allocate','amount_kobo':a['gross'],'bucket':a['fee'],'evidence':digest,'journal':j.pk,'movement':None,'batch':b.pk,'winner':None,'occurred_at':line.occurred_at.isoformat(),'reason':'Reviewed grouped/partial provider credit','actor':str(actor.pk)})
    for a,lines,case in deduction_plans:
        k=finance.PREFIX+a['campaign']+':deduction:'+str(case.pk)+(f':{b.pk}' if 'requested_amount' in a else '');j=post_journal(reference=k,occurred_at=line.occurred_at,description='Reviewed provider case deducted from actual settlement',lines=lines)
        record_event(key=k,kind=finance.POSTING,payload={'campaign':a['campaign'],'invoice':a['invoice'],'operation':'provider_refund_allocate','amount_kobo':a['amount'],'bucket':a['fee_part'],'evidence':a['evidence'],'journal':j.pk,'movement':None,'batch':b.pk,'provider_case':case.pk,**({'requested_amount':a['requested_amount']} if 'requested_amount' in a else {}),'winner':None,'occurred_at':line.occurred_at.isoformat(),'reason':'Reviewed provider deduction from exact net bank credit','actor':str(actor.pk)})
        case.status='recorded';case.save(update_fields=['status','updated_at'])
    for item in netted:post_netted(actor,b,m,item)
    validate_batch(b)
    for identity in {a['campaign'] for a in allocations+reversals+netted if a.get('campaign')}:
        reconcile_campaign(identity)
        from .business_acquisition_m26a import process_campaign_settlement_safely, reconcile_campaign_refund_safely
        process_campaign_settlement_safely(identity)
        reconcile_campaign_refund_safely(identity)
    return b
