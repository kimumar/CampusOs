"""Post separately verified tax/direct-cost recoveries after commercial refunds.
Original reward reversals remain frozen; no automatic re-accrual or payout.
"""
from django.db import transaction
from django.db.models import Sum
from cwic.models import BankStatementLine,BankMovement055m,DomainEvent,FinanceAttachment
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.services import post_journal,record_event
from .models import CommercialSettlementM15
from .commercial_collection_m15 import gate,lock,documents
from .r12_rules import recovery_lines

KIND='business.commercial_cost_recovery_r12'


def validated_recovery(row,event,kind):
    """Use the same bank, evidence, chronology and journal checks on replay and readback."""
    from .commercial_advance_r66 import settlement_processing_fee
    from .m15_refund_time_r86 import has_earlier_refund
    from .m15_receipt_r87 import settlement_context
    if kind not in ('tax','direct_cost'):raise ValueError('Invalid recovery kind')
    original=row.tax_movement if kind=='tax' else row.direct_cost_movement
    cap=row.tax_kobo if kind=='tax' else row.direct_cost_kobo-settlement_processing_fee(row)
    p=event.payload
    if not original or event.kind!=KIND or p.get('settlement')!=row.pk or p.get('cost_kind')!=kind or p.get('reward_adjusted') is not False:
        raise ValueError('Invalid cost recovery source')
    documents(p['evidence'],original.evidence_sha256,settlement_context(row)[1],row.delivery_sha256,row.agreement.contract_sha256)
    m=BankMovement055m.objects.select_related('statement','journal').get(pk=p['movement'])
    amount=p['amount_kobo'];at=m.statement.occurred_at
    if event.key!=f'r12-cost-recovery:{m.statement_id}' or m.journal.occurred_at!=at or at<original.statement.occurred_at or not has_earlier_refund(row,at) or m.kind!='commercial_cost_recovery_r12' or m.evidence_sha256!=p['evidence'] or m.statement.signed_kobo!=amount or m.journal.reference!=event.key or sorted(m.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(recovery_lines(kind,amount,0,cap)):
        raise ValueError('Prior cost recovery journal or bank evidence mismatch')
    return amount


def recovery_totals(row):
    """Read only; do not infer refunds of tax, cost or processing fees."""
    from .commercial_advance_r66 import settlement_processing_fee
    caps={'tax':row.tax_kobo,'direct_cost':row.direct_cost_kobo-settlement_processing_fee(row)}
    totals=dict.fromkeys(caps,0);seen=set();proofs=set()
    events=list(DomainEvent.objects.filter(kind=KIND,payload__settlement=row.pk).order_by('pk')[:1001])
    if len(events)>1000:raise ValueError('Cost recovery history requires review')
    for event in events:
        p=event.payload;kind=p.get('cost_kind');amount=validated_recovery(row,event,kind)
        if p['movement'] in seen or p['evidence'] in proofs or totals[kind]+amount>caps[kind]:raise ValueError('Duplicate or excessive cost recovery')
        seen.add(p['movement']);proofs.add(p['evidence']);totals[kind]+=amount
    return totals


@transaction.atomic
def recover(actor,settlement_id,statement_id,kind,evidence,attested):
    gate(actor);lock()
    row=CommercialSettlementM15.objects.select_for_update().get(pk=settlement_id)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    if kind not in ('tax','direct_cost') or attested is not True:raise ValueError('Independent adjustment review required')
    original=row.tax_movement if kind=='tax' else row.direct_cost_movement
    from .commercial_advance_r66 import settlement_processing_fee
    cap=row.tax_kobo if kind=='tax' else row.direct_cost_kobo-settlement_processing_fee(row)
    from .m15_refund_time_r86 import has_earlier_refund
    if not original or not row.refunds.exists() or line.occurred_at<original.statement.occurred_at or not has_earlier_refund(row,line.occurred_at):raise ValueError('Original cost and earlier refund required')
    check(actor,line.bank_reference,line.occurred_at,evidence);documents(evidence)
    from .m15_receipt_r87 import settlement_context
    if evidence in (original.evidence_sha256,settlement_context(row)[1],row.delivery_sha256,row.agreement.contract_sha256):raise ValueError('Separate recovery evidence required')
    key=f'r12-cost-recovery:{line.pk}'
    old=DomainEvent.objects.filter(key=key).first()
    if old:
        if (old.payload['settlement'],old.payload['cost_kind'],old.payload['evidence'])!=(row.pk,kind,evidence):raise ValueError('Recovery identity conflict')
        if validated_recovery(row,old,kind)!=line.signed_kobo or old.payload['movement']!=BankMovement055m.objects.get(statement=line).pk:raise ValueError('Recovery replay mismatch')
        aggregate=recovery_totals(row)[kind]
        if not 0<aggregate<=cap:raise ValueError('Recovery replay exceeds original cost')
        return old
    FinanceAttachment.objects.select_for_update().get(sha256=evidence)
    from .campaign_finance_r65 import evidence as unique_evidence
    unique_evidence(evidence)
    if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Bank credit already allocated')
    prior=recovery_totals(row)[kind]
    lines=recovery_lines(kind,line.signed_kobo,prior,cap)
    journal=post_journal(reference=key,occurred_at=line.occurred_at,description='Independently reviewed recovery of refunded commercial cost',lines=lines)
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='commercial_cost_recovery_r12',evidence_sha256=evidence,reviewed_by=actor)
    return record_event(key=key,kind='business.commercial_cost_recovery_r12',payload={'settlement':row.pk,'cost_kind':kind,'amount_kobo':line.signed_kobo,'movement':movement.pk,'evidence':evidence,'actor':str(actor.pk),'reward_adjusted':False})
