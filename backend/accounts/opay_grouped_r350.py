"""Positive OPay commercial tranche evidence bound to the shared bank writer.

No provider request, delivery authorization or settlement activation is made here.
The external contract gate applies to new posting, not historical reconciliation.
"""
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, FinanceAttachment
from cwic.finance055k import source_evidence
from cwic.services import record_event
from . import campaign_checkout_r66 as checkout, campaign_finance_r65 as finance
from . import opay_bank_m51a as single, opay_live_m51a as live, opay_commercial_live_m51a as commercial
from .models import CommerceReceiptM01
from .opay_contract_m51a import Quote
from .opay_grouped_rules_r350 import normalize, require_grouped_contract, require_allocation

RECEIPT='finance.opay_grouped_receipt_r350'


def _key(identity):return 'opay-grouped-receipt:'+identity


def _provider(invoice,item,statement_at=None,*,require_verified=False):
    identity=invoice.payload['campaign'];i=checkout.intent(identity)
    if not commercial.is_opay_intent(i):raise ValueError('Exact live OPay commercial reservation required')
    b=i.payload
    if (b['invoice'],b['route'],b['account'],b['amount_kobo'])!=(invoice.pk,invoice.payload.get('route','direct'),invoice.payload['partner'],invoice.payload['total_kobo']):
        raise ValueError('Invoice binding mismatch')
    q=Quote(b['reference'],b['amount_kobo'],b['account'],b['method'])
    order=live._order(q,b)
    success=live._lookup('opay-live-commercial-success:'+q.reference,live.SUCCESS)
    if order!=item['order'] or item['gross_total']!=q.amount_kobo or success!={**b,'order':order,'status':'SUCCESS','voided':False}:
        raise ValueError('Exact independently verified original order required')
    row=CommerceReceiptM01.objects.get(provider='opay',sandbox=False,payment__isnull=True,reference=q.reference,user_id=q.account_id,amount_kobo=q.amount_kobo)
    if require_verified:
        row=CommerceReceiptM01.objects.select_for_update().get(pk=row.pk)
        if row.state!='verified':raise ValueError('Unresolved or adverse original receipt')
    at=parse_datetime(item['paid_at'])
    if not at or at.utcoffset() is None or at<i.created_at.replace(microsecond=0) or (statement_at is not None and at>statement_at):
        raise ValueError('Payment or settlement chronology mismatch')
    if DomainEvent.objects.filter(kind=single.KIND,key=single._key(identity)).exists():
        raise ValueError('Single credit route already reserved')
    return {'provider':'opay','reference':q.reference,'provider_id':order,'gross_kobo':item['gross_total'],
            'fee_kobo':item['fee_total'],'paid_at':item['paid_at'],'merchant':b['merchant'],
            'campaign':identity,'invoice':invoice.pk,'route':b['route'],'account':b['account']}


def receipt(invoice):
    e=DomainEvent.objects.get(kind=RECEIPT,key=_key(invoice.payload['campaign']));p=e.payload
    source_evidence(p['first_report'])
    item={'order':p['provider_id'],'gross_total':p['gross_kobo'],'fee_total':p['fee_kobo'],'paid_at':p['paid_at']}
    if p!={**_provider(invoice,item),'first_report':p['first_report']}:
        raise ValueError('Reviewed original OPay receipt changed')
    if type(p['fee_kobo']) is not int or not 0<=p['fee_kobo']<p['gross_kobo']:raise ValueError('Invalid original fee')
    return p


def prepare(line,report,bank_digest,requested,*,actor=None):
    require_grouped_contract()
    report=normalize(report,bank_digest,requested,line.signed_kobo)
    for d in sorted((report['digest'],bank_digest)):
        FinanceAttachment.objects.select_for_update().get(sha256=d);finance.evidence(d)
    from cwic.models import BankSettlement,BankStatementLine,BankMovement055m
    if BankStatementLine.objects.filter(bank_reference=line.bank_reference).exclude(pk=line.pk).exists() or BankMovement055m.objects.filter(statement__bank_reference=line.bank_reference).exists():raise ValueError('Ambiguous or allocated bank reference')
    if BankSettlement.objects.filter(evidence_sha256__in=(report['digest'],bank_digest)).exists():raise ValueError('Provider report already allocated as bank evidence')
    merchants=set();sponsors=[]
    for item in report['items']:
        if 'agreement' in item:
            from .opay_grouped_sponsor_r351 import prepare as prepare_sponsor
            a,merchant=prepare_sponsor(actor,line,item,report['digest'],bank_digest)
            sponsors.append(a);merchants.add(merchant);continue
        _,invoice=checkout.billing(item['campaign'])
        p=_provider(invoice,item,line.occurred_at,require_verified=True);merchants.add(p['merchant'])
        old=DomainEvent.objects.filter(kind=RECEIPT,key=_key(item['campaign'])).first()
        if old:
            if receipt(invoice)!={**p,'first_report':old.payload['first_report']}:raise ValueError('Conflicting original order facts')
        else:record_event(key=_key(item['campaign']),kind=RECEIPT,payload={**p,'first_report':report['digest']})
    if len(merchants)!=1:raise ValueError('Cannot combine different merchant accounts')
    return report,sponsors


def validate_group(batch,m):
    p=batch.payload;allocations=p['allocations']
    if p.get('provider_batch') or p.get('subscription_settlement') or p.get('reversals') or p.get('netted') or p.get('zero_clearing') or p.get('reviewed_deductions'):
        raise ValueError('OPay mixed, netted or zero settlement not accepted')
    report=normalize(p['opay_report'],p['evidence'],[(a['campaign'],a['gross']) for a in allocations],m.statement.signed_kobo)
    if report!=p['opay_report']:raise ValueError('Noncanonical reviewed report')
    digest=report['digest'];source_evidence(digest)
    from .campaign_settlement_r67 import BATCH
    if DomainEvent.objects.filter(kind=BATCH,payload__opay_report__digest=digest).exclude(pk=batch.pk).exists():raise ValueError('Reused provider settlement report')
    by_id={a['campaign']:a for a in allocations};merchants=set()
    from . import opay_grouped_sponsor_r351 as sponsor
    sponsor_items={x['agreement']:x for x in report['items'] if 'agreement' in x}
    sponsors=p.get('sponsor_allocations',[])
    ev=list(DomainEvent.objects.filter(kind=sponsor.ALLOCATION,payload__batch=batch.pk))
    if len(ev)!=len(sponsors) or len(sponsors)!=len(sponsor_items) or {a['agreement'] for a in sponsors}!=set(sponsor_items):
        raise ValueError('Missing or extra sponsorship allocation')
    for a in sponsors:
        matches=[x for x in ev if x.payload['agreement']==a['agreement']]
        if len(matches)!=1:raise ValueError('Duplicate sponsor allocation')
        merchants.add(sponsor.validate(batch,m,sponsor_items[a['agreement']],a,matches[0]))
    for item in report['items']:
        if 'agreement' in item:continue
        a=by_id[item['campaign']];_,invoice=checkout.billing(item['campaign'])
        actual=_provider(invoice,item,m.statement.occurred_at)
        saved=receipt(invoice);merchants.add(saved['merchant'])
        if saved!={**actual,'first_report':saved['first_report']} or a['provider_id']!=item['order'] or a['invoice']!=invoice.pk:
            raise ValueError('Reviewed original receipt and allocation mismatch')
        require_allocation(item,a['prior'],a['gross'],a['fee'])
        first=DomainEvent.objects.get(kind=BATCH,payload__opay_report__digest=saved['first_report'])
        if first.pk>batch.pk or not any(x.get('campaign')==item['campaign'] and x['order']==item['order'] and x['gross_total']==item['gross_total'] and x['fee_total']==item['fee_total'] and x['paid_at']==item['paid_at'] for x in first.payload['opay_report']['items']):
            raise ValueError('Missing original grouped receipt evidence')
    if len(merchants)!=1:raise ValueError('Mixed merchant settlement evidence')
