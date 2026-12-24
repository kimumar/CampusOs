"""Owner-reviewed single-invoice OPay bank credit, using existing finance writers.
No provider fee API is assumed. No payout, refund, or delivery authorization.
"""
from django.db import transaction
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, BankStatementLine, FinanceAttachment
from cwic.services import record_event
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from . import campaign_checkout_r66 as checkout, campaign_finance_r65 as finance
from . import opay_live_m51a as live, opay_commercial_live_m51a as commercial
from .commercial_collection_m15 import gate, lock
from .models import CommerceReceiptM01
from .opay_contract_m51a import Quote
from .opay_bank_rules_m51a import reviewed_credit

KIND='finance.opay_reviewed_single_credit_m51a'


def _key(identity):
    return 'opay-reviewed-credit:'+identity


def _proof(invoice, payload):
    """Read-only historical proof; no current credential dependency."""
    identity=invoice.payload['campaign'];i=checkout.intent(identity)
    if not commercial.is_opay_intent(i):raise ValueError('OPay intent required')
    b=i.payload
    if (b['invoice'],b['route'],b['account'],b['amount_kobo']) != (invoice.pk,invoice.payload.get('route','direct'),invoice.payload['partner'],invoice.payload['total_kobo']):
        raise ValueError('Invoice binding conflict')
    q=Quote(b['reference'],b['amount_kobo'],b['account'],b['method'])
    order=live._order(q,b)
    success=live._lookup('opay-live-commercial-success:'+q.reference,live.SUCCESS)
    row=CommerceReceiptM01.objects.get(provider='opay',sandbox=False,payment__isnull=True,reference=q.reference,user_id=q.account_id,amount_kobo=q.amount_kobo)
    line=BankStatementLine.objects.get(pk=payload['statement'])
    result=reviewed_credit(b,success,order=order,gross=payload['gross_kobo'],fee=payload['fee_kobo'],net=payload['net_kobo'],statement_net=line.signed_kobo,paid_at=parse_datetime(payload['paid_at']),reserved_at=i.created_at,statement_at=line.occurred_at,report_digest=payload['report_evidence'],bank_digest=payload['bank_evidence'])
    if payload != {**result,'statement':line.pk,'campaign':identity,'invoice':invoice.pk,'route':b['route'],'account':b['account'],'actor':payload['actor']}:
        raise ValueError('Reviewed allocation identity conflict')
    source_evidence(payload['report_evidence']);source_evidence(payload['bank_evidence'])
    return result,row,line


def settlement_data(invoice):
    event=DomainEvent.objects.get(key=_key(invoice.payload['campaign']),kind=KIND)
    result,_,_= _proof(invoice,event.payload)
    return {**result,'statement':event.payload['statement']}


def require_statement(provider,line,digest,*,gross=None):
    if provider.get('provider')=='opay' and (provider['statement']!=line.pk or provider['bank_evidence']!=digest or (gross is not None and gross!=provider['gross_kobo'])):
        raise ValueError('Exact reviewed OPay single-credit statement required')


@transaction.atomic
def fund(actor,identity,expected,statement_id,report_digest,bank_digest,order,gross,fee,net,paid_at,attested):
    live.require_contract();gate(actor);lock()
    c,invoice=checkout._bound(identity,actor,True)
    from .campaigns_r64 import require_revision
    require_revision(c,expected)
    from .opay_grouped_r350 import RECEIPT
    if DomainEvent.objects.filter(kind=RECEIPT,payload__campaign=identity).exists():raise ValueError('OPay grouped route already reserved')
    i=checkout.intent(identity)
    if not commercial.is_opay_intent(i) or attested is not True:raise ValueError('Explicit independent provider report review required')
    b=i.payload;q=Quote(b['reference'],b['amount_kobo'],b['account'],b['method'])
    bound_order=live._order(q,b)
    if order!=bound_order:raise ValueError('Provider report order mismatch')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,bank_digest)
    result=reviewed_credit(b,live._lookup('opay-live-commercial-success:'+q.reference,live.SUCCESS),order=order,gross=gross,fee=fee,net=net,statement_net=line.signed_kobo,paid_at=paid_at,reserved_at=i.created_at,statement_at=line.occurred_at,report_digest=report_digest,bank_digest=bank_digest)
    payload={**result,'statement':line.pk,'campaign':identity,'invoice':invoice.pk,'route':b['route'],'account':b['account'],'actor':str(actor.pk)}
    _,row,_=_proof(invoice,payload)
    CommerceReceiptM01.objects.select_for_update().get(pk=row.pk)
    old=DomainEvent.objects.filter(key=_key(identity),kind=KIND).first()
    if old:
        if old.payload!=payload:raise ValueError('Conflicting reviewed credit retry')
    else:
        if row.state!='verified':raise ValueError('Adverse or unresolved provider receipt')
        # Finance settings lock serializes all reviewed commercial allocations.
        for digest in sorted((report_digest,bank_digest)):
            FinanceAttachment.objects.select_for_update().get(sha256=digest)
            finance.evidence(digest)
        if DomainEvent.objects.filter(kind__in=(KIND,'finance.opay_subscription_bank_credit_m51a','finance.opay_sponsor_credit_m51a'),payload__bank_evidence__in=(bank_digest,report_digest)).exists() or DomainEvent.objects.filter(kind__in=(KIND,'finance.opay_subscription_bank_credit_m51a','finance.opay_sponsor_credit_m51a'),payload__report_evidence__in=(bank_digest,report_digest)).exists():raise ValueError('Evidence already allocated')
        record_event(key=_key(identity),kind=KIND,payload=payload)
    # Both writers independently validate the exact provider receipt and bank line.
    # A failure rolls back the evidence event and all journals in the same transaction.
    if b['route']=='m15':
        from .commercial_advance_r66 import receive
        return receive(actor,invoice.pk,line.pk,bank_digest,True,provider=True,provider_gross=gross)
    return finance.post(actor,identity,'provider_receive',bank_digest,statement_id=line.pk,attested=True,reason='Reviewed OPay single bank credit')
