"""Gated final subscription reversal accounting through existing ledger.
No outbound refund, dispute, bank transfer or provider API is implemented here.
"""
from django.db import transaction
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, FinanceAttachment, PaymentReversal055k
from cwic.services import record_event
from cwic.finance053 import check
from .models import StudentUser, SubscriptionPayment, CampusBusinessSettings, CommerceReceiptM01
from . import opay_live_m51a as live
from .opay_reversal_rules_m51a import reviewed_reversal
from .payment_guard034 import is_opay_reference

KIND='finance.opay_reviewed_reversal_m51a'
# Must not be turned on by credentials/configuration alone. Direct merchant final
# refund/dispute identity and clearing evidence contract still requires acceptance.
FINAL_REVERSAL_CONTRACT_ACCEPTED=False


def _payload(payment, *, case_id, kind, amount, occurred_at, report_digest, clearing_digest):
    from cwic.finance055k import source_evidence
    if not payment.verified or not payment.verified_at or not is_opay_reference(payment.external_reference):
        raise ValueError('Verified original OPay payment required')
    row=CommerceReceiptM01.objects.filter(payment=payment,user_id=payment.user_id,provider='opay',sandbox=False,reference=payment.external_reference,amount_kobo=payment.amount_ngn*100,state__in=('verified','review')).first()
    if row is None:raise ValueError('Original live OPay receipt required')
    q,b=live._bound(row);order=live._order(q,b)
    success=live._lookup('opay-live-success:'+q.reference,live.SUCCESS)
    payload=reviewed_reversal(b,success,order=order,case_id=case_id,kind=kind,amount=amount,occurred_at=occurred_at,verified_at=payment.verified_at,report_digest=report_digest,clearing_digest=clearing_digest)
    source_evidence(report_digest);source_evidence(clearing_digest)
    return payload


def require_review(payment, reference, kind, amount, occurred_at, evidence):
    """Called by shared reversal writer AND historical reversal verifier."""
    event=DomainEvent.objects.filter(key=reference,kind=KIND).first()
    if event is None:raise ValueError('OPay final reversal evidence required')
    data=event.payload
    expected=_payload(payment,case_id=data['case_id'],kind=kind,amount=amount,occurred_at=occurred_at,report_digest=evidence,clearing_digest=data['clearing_evidence'])
    if reference!=expected['reference'] or data!=expected:raise ValueError('OPay reversal evidence conflict')
    return event


@transaction.atomic
def record_reviewed(*,actor,payment_reference,case_id,kind,amount,occurred_at,report_digest,clearing_digest,attested,posting_at=None,posting_reason=''):
    from .business_m09 import owner
    from cwic.finance055k import record_reversal
    live.require_contract()
    if FINAL_REVERSAL_CONTRACT_ACCEPTED is not True:raise ValueError('OPay final reversal contract not accepted')
    owner(actor,lock=True)
    if attested is not True:raise ValueError('Explicit final case and clearing evidence review required')
    check(actor,case_id,occurred_at,report_digest);check(actor,case_id,occurred_at,clearing_digest)
    loc=SubscriptionPayment.objects.filter(external_reference=payment_reference,verified=True).values('pk','user_id').first()
    if loc is None:raise ValueError('Verified original payment required')
    StudentUser.objects.select_for_update().get(pk=loc['user_id'])
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    payment=SubscriptionPayment.objects.select_for_update().get(**loc)
    payload=_payload(payment,case_id=case_id,kind=kind,amount=amount,occurred_at=occurred_at,report_digest=report_digest,clearing_digest=clearing_digest)
    ref=payload['reference'];old=DomainEvent.objects.filter(key=ref).first()
    if old:
        if old.kind!=KIND or old.payload!=payload:raise ValueError('Conflicting OPay reversal retry')
    else:
        for digest in sorted((report_digest,clearing_digest)):
            FinanceAttachment.objects.select_for_update().get(sha256=digest)
        if (DomainEvent.objects.filter(kind__in=(KIND,'finance.opay_commercial_final_case_m51a','finance.opay_sponsor_final_case_m51a'),payload__report_evidence__in=(report_digest,clearing_digest)).exists()
                or DomainEvent.objects.filter(kind=KIND,payload__clearing_evidence__in=(report_digest,clearing_digest)).exists()
                or DomainEvent.objects.filter(kind__in=('finance.opay_commercial_final_case_m51a','finance.opay_sponsor_final_case_m51a'),payload__bank_evidence__in=(report_digest,clearing_digest)).exists()
                or PaymentReversal055k.objects.filter(evidence_sha256__in=(report_digest,clearing_digest)).exists()):raise ValueError('Reversal evidence already allocated')
        record_event(key=ref,kind=KIND,payload=payload)
    # Existing writer validates cumulative cap, journals, commission and entitlement.
    return record_reversal(actor=actor,payment_reference=payment_reference,reference=ref,kind=kind,amount=amount,occurred_at=occurred_at,evidence=report_digest,posting_at=posting_at,posting_reason=posting_reason)
