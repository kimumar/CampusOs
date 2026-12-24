"""Reviewed standalone direct commercial reversals. No merchant API or transfer.
The final case gate is deliberately separate from checkout and remains disabled.
"""
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, ProviderCase055l, BankStatementLine, FinanceAttachment
from cwic.services import record_event
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from . import campaign_checkout_r66 as checkout, campaign_finance_r65 as finance
from . import opay_live_m51a as live, opay_reversal_m51a as reversal, opay_bank_m51a as bank
from .commercial_collection_m15 import gate, lock
from .opay_reversal_rules_m51a import reviewed_commercial_reversal

KIND='finance.opay_commercial_final_case_m51a'


def _proof(invoice, *, case_id, kind, amount, occurred_at, report_digest, bank_digest, statement_id):
    identity=invoice.payload['campaign']
    _, original=checkout.billing(identity)
    route=invoice.payload.get('route','direct')
    if route not in ('direct','m15') or original.pk!=invoice.pk or original.payload!=invoice.payload:
        raise ValueError('Original standalone commercial invoice required')
    intent=checkout.intent(identity)
    if not intent or intent.payload.get('provider')!='opay':raise ValueError('Original OPay invoice required')
    binding=intent.payload
    line=BankStatementLine.objects.get(pk=statement_id)
    from .opay_grouped_r350 import RECEIPT,receipt
    if DomainEvent.objects.filter(kind=RECEIPT,payload__campaign=identity).exists():
        from .campaign_settlement_r67 import BATCH,validate_batch
        credit=receipt(invoice);credit_digests=set()
        collected=0;last=parse_datetime(credit['paid_at'])
        if route=='m15':
            from .commercial_advance_r66 import ADVANCE
            events=list(DomainEvent.objects.filter(kind=ADVANCE,payload__agreement=invoice.pk).order_by('pk')[:1001])
        else:events=list(DomainEvent.objects.filter(kind=finance.POSTING,payload__campaign=identity,payload__operation='provider_allocate').order_by('pk')[:1001])
        if len(events)>1000:raise ValueError('Grouped credit allocation bound exceeded')
        for e in events:
            group=DomainEvent.objects.get(pk=e.payload['batch'],kind=BATCH)
            m=validate_batch(group)
            collected+=e.payload['amount_kobo'];last=max(last,m.statement.occurred_at)
            credit_digests.update((group.payload['evidence'],group.payload['opay_report']['digest']))
        if (route=='m15' and collected!=credit['gross_kobo']) or amount>collected or occurred_at<last:raise ValueError('Final reversal exceeds or predates original grouped settlement')
    else:
        credit=bank.settlement_data(invoice)
        credit_digests={credit['report_evidence'],credit['bank_evidence']}
    success=live._lookup('opay-live-commercial-success:'+binding['reference'],live.SUCCESS)
    result=reviewed_commercial_reversal(binding,success,order=credit['provider_id'],case_id=case_id,kind=kind,amount=amount,
        occurred_at=occurred_at,paid_at=parse_datetime(credit['paid_at']),bank_at=line.occurred_at,bank_amount=line.signed_kobo,
        report_digest=report_digest,bank_digest=bank_digest,credit_digests=credit_digests,allow_m15=route=='m15')
    source_evidence(report_digest);source_evidence(bank_digest)
    return {**result,'statement':line.pk}


def validate_case(invoice,row):
    """Revalidate historical evidence without requiring credentials or gate activation."""
    p=row.snapshot
    event=DomainEvent.objects.get(key=p['review_key'],kind=KIND)
    data=event.payload
    expected=_proof(invoice,case_id=data['case_id'],kind=data['kind'],amount=data['amount_kobo'],occurred_at=parse_datetime(data['occurred_at']),report_digest=data['report_evidence'],bank_digest=data['bank_evidence'],statement_id=data['statement'])
    if data!=expected or event.key!=data['review_key'] or row.kind!=data['case_kind'] or row.provider_id!=data['case_token'] or row.event!='opay.owner_review' or row.event_digest!=data['report_evidence'] or p!=snapshot(data):raise ValueError('Commercial final case binding mismatch')
    return data


def snapshot(data):
    return {'provider':'opay','review_key':data['review_key'],'commercial_campaign':data['campaign'],'reference':data['reference'],'gross_kobo':data['gross_kobo'],'amount_kobo':data['amount_kobo'],'occurred_at':data['occurred_at'],'final_review':True,'linked_dispute':False,'status':'owner_reviewed_final'}


def require_debit(invoice,row,line,digest):
    data=validate_case(invoice,row)
    if (data['statement'],data['bank_evidence'])!=(line.pk,digest):raise ValueError('Exact reviewed OPay reversal debit required')


@transaction.atomic
def post(actor,identity,expected,statement_id,case_id,kind,amount,occurred_at,report_digest,bank_digest,attested,reason,fee_part,*,allocations=''):
    live.require_contract()
    if reversal.FINAL_REVERSAL_CONTRACT_ACCEPTED is not True:raise ValueError('OPay final reversal contract not accepted')
    gate(actor);lock()
    from .campaigns_r64 import require_revision
    c,invoice=checkout._bound(identity,actor,True);require_revision(c,expected)
    if attested is not True or c.payload['state'] not in ('closed','rejected'):raise ValueError('Closed or rejected campaign and explicit independent evidence review required')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,case_id,occurred_at,report_digest);check(actor,line.bank_reference,line.occurred_at,bank_digest)
    data=_proof(invoice,case_id=case_id,kind=kind,amount=amount,occurred_at=occurred_at,report_digest=report_digest,bank_digest=bank_digest,statement_id=line.pk)
    old=DomainEvent.objects.filter(key=data['review_key']).first()
    if old:
        if old.kind!=KIND or old.payload!=data:raise ValueError('Conflicting reversal retry')
        row=ProviderCase055l.objects.select_for_update().get(kind=data['case_kind'],provider_id=data['case_token']);validate_case(invoice,row)
    else:
        for digest in sorted((report_digest,bank_digest)):FinanceAttachment.objects.select_for_update().get(sha256=digest)
        finance.evidence(report_digest);finance.evidence(bank_digest)
        if DomainEvent.objects.filter(kind__in=(KIND,reversal.KIND,'finance.opay_sponsor_final_case_m51a'),payload__report_evidence__in=(report_digest,bank_digest)).exists() or DomainEvent.objects.filter(kind__in=(KIND,'finance.opay_sponsor_final_case_m51a'),payload__bank_evidence__in=(report_digest,bank_digest)).exists() or DomainEvent.objects.filter(kind=reversal.KIND,payload__clearing_evidence__in=(report_digest,bank_digest)).exists():raise ValueError('Reversal evidence already allocated')
        record_event(key=data['review_key'],kind=KIND,payload=data)
        row=ProviderCase055l.objects.create(kind=data['case_kind'],provider_id=data['case_token'],event='opay.owner_review',event_digest=report_digest,status='review',snapshot=snapshot(data),next_due=timezone.now())
    if invoice.payload.get('route')=='m15':
        if fee_part!=amount or c.payload['state']!='closed':raise ValueError('Closed M15 agreement and signed fee only required')
        from .commercial_reversal_r68 import settle
        return settle(actor,identity,row.pk,line.pk,bank_digest,True,allocations=allocations)
    if allocations:raise ValueError('Tranche allocations apply only to M15')
    return finance.post(actor,identity,'provider_refund',bank_digest,statement_id=line.pk,bucket=fee_part,reason=reason,attested=True,provider_case_id=row.pk)


def require_m15_debit(advance, line, digest, case_id):
    """Guard existing M15 writers against unbound OPay cash debits."""
    identity=advance.payload['campaign']
    intent=checkout.intent(identity)
    if not intent or intent.payload.get('provider')!='opay':
        if case_id is not None:raise ValueError('OPay case supplied for another provider')
        return
    from .campaign_reversals_r67 import case_for_post
    from .commercial_advance_r66 import advance_rows
    from .models import CommercialAgreementM15
    _,invoice=checkout.billing(identity)
    if invoice.payload.get('route')!='m15' or invoice.pk!=advance.payload['agreement'] or advance.payload.get('provider_reference')!=intent.payload['reference'] or advance.payload.get('batch') is not None or advance.payload.get('zero_batch') is not None or advance.payload['amount_kobo']!=intent.payload['amount_kobo']:
        raise ValueError('Original full standalone M15 OPay credit required')
    if advance_rows(CommercialAgreementM15.objects.get(pk=invoice.pk)).count()!=1:raise ValueError('Grouped OPay reversal unsupported')
    case=case_for_post(invoice,case_id,allow_opay=True)
    if case.snapshot.get('provider')!='opay':raise ValueError('OPay final case required')
    require_debit(invoice,case,line,digest)
