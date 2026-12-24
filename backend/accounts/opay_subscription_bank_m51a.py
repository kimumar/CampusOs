"""Reviewed full, standalone subscription bank credit. No provider API assumed.
Uses existing bank settlement, statement, journal and payment relations. The
shared writer independently requires this evidence for any OPay payment.
"""
from django.db import transaction
from django.utils.dateparse import parse_datetime
from cwic.models import (BankSettlement, BankSettlementPayment, BankStatementLine,
                         DomainEvent, FinanceAttachment, PaymentReversal055k)
from cwic.services import record_event
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from .models import SubscriptionPayment, CommerceReceiptM01, CampusBusinessSettings
from . import opay_live_m51a as live
from .opay_bank_rules_m51a import reviewed_subscription_credit

KIND='finance.opay_subscription_bank_credit_m51a'
COMMERCIAL_KIND='finance.opay_reviewed_single_credit_m51a'


def _key(payment):
    return 'opay-subscription-bank:'+str(payment.pk)


def _proof(payment, line, *, order, gross, fee, net, report_digest, bank_digest):
    if not payment.verified or not payment.verified_at:
        raise ValueError('Verified payment required')
    receipt=CommerceReceiptM01.objects.get(payment=payment, provider='opay', sandbox=False,
        user_id=payment.user_id, reference=payment.external_reference, amount_kobo=payment.amount_ngn*100)
    q,b=live._bound(receipt)
    if live._order(q,b)!=order:raise ValueError('Wrong provider order')
    success=live._lookup('opay-live-success:'+q.reference,live.SUCCESS)
    result=reviewed_subscription_credit(b,success,order=order,gross=gross,fee=fee,net=net,
        statement_net=line.signed_kobo,verified_at=payment.verified_at,statement_at=line.occurred_at,
        report_digest=report_digest,bank_digest=bank_digest)
    source_evidence(report_digest);source_evidence(bank_digest)
    return {**result,'statement':line.pk,'bank_reference':line.bank_reference},receipt


def require_review(payment, *, reference, bank_reference, settled_at, gross, fee, net, evidence, reversal_ids):
    """Shared bank writer guard; no mixed or netted OPay batches in this contract."""
    live.require_contract()
    event=DomainEvent.objects.filter(key=_key(payment),kind=KIND).first()
    if event is None:raise ValueError('Independent OPay subscription bank evidence required')
    p=event.payload
    line=BankStatementLine.objects.select_for_update().get(pk=p['statement'])
    proof,receipt=_proof(payment,line,order=p['provider_id'],gross=gross,fee=fee,net=net,
        report_digest=p['report_evidence'],bank_digest=evidence)
    if (p!=proof or reference!=event.key or bank_reference!=line.bank_reference or settled_at!=line.occurred_at or reversal_ids):
        raise ValueError('OPay bank settlement identity conflict')
    if BankStatementLine.objects.filter(bank_reference=line.bank_reference).exclude(pk=line.pk).exists():raise ValueError('Ambiguous bank reference requires review')
    old=BankSettlement.objects.filter(reference=reference).first()
    if old:
        if line.settlement_id!=old.pk:raise ValueError('Existing OPay bank match conflict')
    else:
        from cwic.accounting055m import unmatched
        if receipt.state!='verified' or PaymentReversal055k.objects.filter(payment=payment).exists() or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():
            raise ValueError('Adverse receipt, reversal or previously allocated bank credit')
    return line


@transaction.atomic
def fund(actor, *, payment_reference, statement_id, order, gross, fee, net, report_digest, bank_digest, attested):
    from .business_m09 import owner
    from cwic.finance053 import match_settlement
    live.require_contract();owner(actor,lock=True)
    if attested is not True:raise ValueError('Confirm independent provider and bank evidence')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    payment=SubscriptionPayment.objects.select_for_update().get(external_reference=payment_reference,verified=True)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,bank_digest)
    proof,receipt=_proof(payment,line,order=order,gross=gross,fee=fee,net=net,report_digest=report_digest,bank_digest=bank_digest)
    key=_key(payment);old=DomainEvent.objects.filter(key=key).first()
    if old:
        if old.kind!=KIND or old.payload!=proof:raise ValueError('Conflicting OPay bank review retry')
    else:
        if receipt.state!='verified' or PaymentReversal055k.objects.filter(payment=payment).exists():raise ValueError('Adverse receipt or reversal requires separate reconciliation')
        for digest in sorted((report_digest,bank_digest)):
            FinanceAttachment.objects.select_for_update().get(sha256=digest)
        for field in ('bank_evidence','report_evidence','clearing_evidence'):
            if DomainEvent.objects.filter(kind__in=(KIND,COMMERCIAL_KIND,'finance.opay_sponsor_credit_m51a','finance.opay_reviewed_reversal_m51a','finance.opay_commercial_final_case_m51a','finance.opay_sponsor_final_case_m51a'),**{f'payload__{field}__in':(report_digest,bank_digest)}).exists():raise ValueError('Evidence already allocated')
        if BankSettlement.objects.filter(evidence_sha256__in=(report_digest,bank_digest)).exists():raise ValueError('Evidence already allocated to bank settlement')
        record_event(key=key,kind=KIND,payload=proof)
    return match_settlement(actor=actor,reference=key,bank_reference=line.bank_reference,settled_at=line.occurred_at,
        gross=gross,fee=fee,net=net,evidence=bank_digest,payment_refs=[payment_reference])



def inspect_reward_credit(pk, *, allow_payment_refunds=False):
    """Read-only exact bank and journal validation; never authorizes payment.

    Historical adverse records require a verified final reversal. Unresolved
    provider status remains a review hold, including for reward reconciliation.
    """
    from cwic.models import JournalEntry, SettlementReversal055m
    from .financial_evidence_rules_r37 import exact_journal
    from .paystack_refund_evidence_r37 import verified_total
    live.require_contract()
    s=BankSettlement.objects.get(pk=pk)
    members=list(s.payments.select_related('payment')[:2])
    lines=list(BankStatementLine.objects.filter(settlement=s)[:2])
    if (len(members)!=1 or len(lines)!=1 or s.deduction_kobo or s.commercial_batch_movement_id
            or s.provider_clearing_batch_id or SettlementReversal055m.objects.filter(settlement=s).exists()):
        raise ValueError('Only standalone unreversed OPay bank allocations qualify')
    payment=members[0].payment;line=lines[0]
    event=DomainEvent.objects.get(key=_key(payment),kind=KIND)
    proof,receipt=_proof(payment,line,order=event.payload['provider_id'],gross=s.gross_kobo,
        fee=s.fee_kobo,net=s.net_kobo,report_digest=event.payload['report_evidence'],bank_digest=s.evidence_sha256)
    if (proof!=event.payload or s.reference!=event.key or s.bank_reference!=line.bank_reference
            or s.settled_at!=line.occurred_at or payment.plan!='monthly'
            or BankStatementLine.objects.filter(bank_reference=line.bank_reference).exclude(pk=line.pk).exists()):
        raise ValueError('OPay bank reward identity mismatch')
    refunded=verified_total(payment)
    if receipt.state!='verified' or refunded:
        if not allow_payment_refunds or not refunded:
            raise ValueError('Adverse OPay payment requires verified final reversal review')
        # A generic final reversal is not evidence that a later adverse case
        # was cleared. Keep any unresolved review state blocked.
        if receipt.state!='verified':raise ValueError('Unresolved OPay adverse status')
    journal=JournalEntry.objects.get(reference=f'bank-settlement:{s.pk}')
    if journal.occurred_at!=s.settled_at:raise ValueError('Bank posting date mismatch')
    expected=[('bank',s.net_kobo,0),('provider_clearing',0,s.gross_kobo)]
    if s.fee_kobo:expected.append(('processing_expense',s.fee_kobo,0))
    exact_journal(journal.lines.values_list('account','debit_kobo','credit_kobo'),expected)
    return {'provider':'opay','settlement':pk,'gross_kobo':s.gross_kobo,'net_kobo':s.net_kobo,
            'allocation_basis':'exact_provider_itemisation','payments':[{'id':payment.pk,'net_kobo':s.net_kobo}]}
