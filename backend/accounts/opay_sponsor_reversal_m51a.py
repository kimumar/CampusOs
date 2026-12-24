"""Owner-reviewed standalone sponsorship reversals, never an external refund API.
Both existing production and final-reversal contract gates must be accepted.
"""
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, BankStatementLine, BankMovement055m, BankSettlement, FinanceAttachment, PaymentReversal055k
from cwic.services import record_event
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from . import opay_sponsor_m51a as sponsor, opay_live_m51a as live, opay_reversal_m51a as reversal
from .commercial_collection_m15 import lock
from .models import SponsorshipAgreementM05 as Agreement
from .opay_reversal_rules_m51a import reviewed_sponsor_reversal

KIND='finance.opay_sponsor_final_case_m51a'


def _proof(row,line,*,case_id,kind,allocation,amount,occurred_at,report,bank):
    _,receipt,q,b=sponsor._bound(row)
    # Reconstruct original bank allocations and journals; partial revoked
    # agreements may return only their actual unconsumed grouped funding.
    from .sponsor_invoice_r14 import installments
    from . import opay_grouped_sponsor_r351 as grouped
    n=installments(row)
    if grouped.events(row).exists():
        if not 0<n<=q.amount_kobo or (n!=q.amount_kobo and allocation!='unused'):
            raise ValueError('Original collected OPay sponsorship principal required')
        events=list(grouped.events(row));from .campaign_settlement_r67 import BATCH
        from cwic.models import BankMovement055m
        funded_at=BankMovement055m.objects.get(pk=events[-1].payload['movement']).statement.occurred_at
        credit_digests={row.contract_evidence}
        for e in events:
            batch=DomainEvent.objects.get(pk=e.payload['batch'],kind=BATCH)
            credit_digests.update((batch.payload['evidence'],batch.payload['opay_report']['digest']))
    else:
        if not row.movement_id or n!=q.amount_kobo:raise ValueError('Full original standalone sponsorship funding required')
        credit=DomainEvent.objects.get(key=f'opay-sponsor-credit:{row.pk}',kind=sponsor.CREDIT).payload
        funded_at=row.movement.statement.occurred_at
        credit_digests={credit['report_evidence'],credit['bank_evidence'],row.contract_evidence}
    if amount>n:raise ValueError('Final sponsorship debit exceeds verified collected principal')
    if receipt.state not in ('verified','review'):raise ValueError('Original verified sponsorship receipt required')
    success=live._lookup('opay-sponsor-success:'+q.reference,live.SUCCESS)
    data=reviewed_sponsor_reversal(b,success,order=live._order(q,b),case_id=case_id,kind=kind,allocation=allocation,amount=amount,occurred_at=occurred_at,funded_at=funded_at,bank_at=line.occurred_at,bank_amount=line.signed_kobo,report_digest=report,bank_digest=bank,credit_digests=credit_digests)
    source_evidence(report);source_evidence(bank)
    return {**data,'statement':line.pk}


def require_debit(row,line,evidence,case_key,allocation,*,posting=False):
    """Historical readback does not depend on credentials or current switches."""
    if not sponsor.intent(row):
        if case_key is not None:raise ValueError('OPay reversal case for another provider')
        return
    if posting:
        live.require_contract()
        if reversal.FINAL_REVERSAL_CONTRACT_ACCEPTED is not True:raise ValueError('OPay final reversal contract not accepted')
    if not case_key:raise ValueError('Reviewed OPay sponsorship final case required')
    event=DomainEvent.objects.get(key=case_key,kind=KIND);p=event.payload
    expected=_proof(row,line,case_id=p['case_id'],kind=p['kind'],allocation=allocation,amount=-line.signed_kobo,occurred_at=parse_datetime(p['occurred_at']),report=p['report_evidence'],bank=evidence)
    if p!=expected or case_key!=p['review_key']:raise ValueError('Sponsorship reversal binding conflict')


@transaction.atomic
def post(actor,agreement_id,statement_id,case_id,kind,allocation,amount,occurred_at,report,bank,reason,attested):
    live.require_contract()
    if reversal.FINAL_REVERSAL_CONTRACT_ACCEPTED is not True:raise ValueError('OPay final reversal contract not accepted')
    from .sponsor_invoice_r14 import gate,credit_note,RETURN
    from .sponsorship_accounting_r38 import consumed_refund,REFUND
    gate(actor);lock()
    row=Agreement.objects.select_for_update().get(pk=agreement_id)
    if attested is not True or not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Explicit final case and bank review required')
    from .opay_grouped_sponsor_r351 import events
    partial_revoked=row.state=='revoked' and not row.movement_id and allocation=='unused' and events(row).exists()
    if not partial_revoked and (not row.movement_id or not row.ends_at or not (row.state=='revoked' or row.ends_at<=timezone.now())):raise ValueError('Funded ended or revoked agreement required')
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,case_id,occurred_at,report);check(actor,line.bank_reference,line.occurred_at,bank)
    data=_proof(row,line,case_id=case_id,kind=kind,allocation=allocation,amount=amount,occurred_at=occurred_at,report=report,bank=bank)
    key=data['review_key'];old=DomainEvent.objects.filter(key=key).first()
    journal_key=(f'sponsor-credit-note:{row.pk}:{line.pk}' if allocation=='unused' else f'sponsor-consumed-return-r38:{row.pk}:{line.pk}')
    event_kind=RETURN if allocation=='unused' else REFUND
    if old:
        if old.kind!=KIND or old.payload!=data:raise ValueError('Conflicting sponsorship case retry')
        e=DomainEvent.objects.get(key=journal_key,kind=event_kind)
        if e.payload.get('opay_case')!=key or e.payload.get('reason')!=reason.strip():raise ValueError('Conflicting sponsorship posting retry')
        from .sponsorship_accounting_r38 import balances
        balances(row)
        return e
    from .campaign_finance_r65 import evidence
    for digest in sorted((report,bank)):
        FinanceAttachment.objects.select_for_update().get(sha256=digest);evidence(digest)
    for field in ('report_evidence','bank_evidence','clearing_evidence'):
        if DomainEvent.objects.filter(kind__in=(KIND,reversal.KIND,'finance.opay_commercial_final_case_m51a'),**{f'payload__{field}__in':(report,bank)}).exists():raise ValueError('Reversal evidence already allocated')
    if (BankSettlement.objects.filter(evidence_sha256__in=(report,bank)).exists() or PaymentReversal055k.objects.filter(evidence_sha256__in=(report,bank)).exists() or BankStatementLine.objects.filter(bank_reference=line.bank_reference).exclude(pk=line.pk).exists() or BankMovement055m.objects.filter(statement__bank_reference=line.bank_reference).exists() or BankSettlement.objects.filter(bank_reference=line.bank_reference).exists()):raise ValueError('Bank evidence already allocated or ambiguous')
    record_event(key=key,kind=KIND,payload=data)
    # Preserve an adverse hold even after posting; no automatic seat revocation,
    # case clearance, renewed delivery or new external transfer is inferred.
    _,receipt,_,_=sponsor._bound(row,locked=True)
    receipt.state='review';receipt.save(update_fields=['state','checked_at'])
    if allocation=='unused':return credit_note(actor,row.pk,line.pk,bank,reason,opay_case=key)
    return consumed_refund(actor,row.pk,line.pk,bank,reason,True,opay_case=key)
