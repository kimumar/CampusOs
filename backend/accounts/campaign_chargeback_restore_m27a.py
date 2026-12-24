"""Owner-reviewed positive bank recovery of an independently recorded direct chargeback.
Uses the existing campaign journal and M14 reconciliation; never initiates a transfer.
"""
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, BankStatementLine, BankMovement055m, ProviderCase055l, FinanceAttachment
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.services import post_journal, record_event
from .commercial_collection_m15 import gate, lock, documents
from .business_rules_m09 import integer
from .campaign_finance_rules_r65 import project


def _original(invoice, original):
    from .campaign_finance_r65 import POSTING
    from .campaign_reversals_r67 import validate_posting
    p=original.payload
    if original.kind!=POSTING or p.get('invoice')!=invoice.pk or p.get('campaign')!=invoice.payload['campaign'] or p.get('operation') not in ('provider_refund','provider_refund_allocate'):
        raise ValueError('Exact original direct provider reversal required')
    case=ProviderCase055l.objects.get(pk=p['provider_case'])
    if case.kind!='dispute' or case.status!='recorded':raise ValueError('Recorded chargeback required; ordinary refunds cannot be restored')
    validate_posting(invoice,original)
    return case


def validate(invoice,row,prior):
    """Called by shared journal reconciliation, not a separate accounting ledger."""
    p=row.payload;allocation=p['bucket'];idx=integer(allocation['original'],0,len(prior)-1)
    original=prior[idx];case=_original(invoice,original)
    if p.get('restores_posting')!=original.pk or p.get('restores_case')!=case.pk or p.get('original_case_digest')!=case.event_digest:
        raise ValueError('Chargeback restoration source conflict')
    if parse_datetime(p['occurred_at'])<parse_datetime(original.payload['occurred_at']):raise ValueError('Recovery precedes chargeback')
    decision=p['decision_evidence'];documents(decision,p['evidence'],original.payload['evidence'],invoice.payload['evidence'])
    if any(decision in (x.payload.get('evidence'),x.payload.get('decision_evidence')) or p['evidence']==x.payload.get('decision_evidence') for x in prior):raise ValueError('Reused recovery evidence')
    if DomainEvent.objects.filter(kind=row.kind,payload__decision_evidence=decision).exclude(pk=row.pk).exists() or DomainEvent.objects.filter(kind=row.kind,payload__evidence=decision).exists():raise ValueError('Reused recovery decision')
    if not FinanceAttachment.objects.filter(sha256=decision,uploaded_by_id=p['actor']).exists():raise ValueError('Owner decision evidence required')
    movement=BankMovement055m.objects.get(pk=p['movement'])
    if str(movement.reviewed_by_id)!=p['actor'] or p.get('winner') is not None:raise ValueError('Recovery review identity conflict')
    if row.key!='campaign-r65:'+invoice.payload['campaign']+':bank:'+str(movement.statement_id):raise ValueError('Recovery bank identity conflict')
    return original


@transaction.atomic
def restore(actor,identity,original_id,statement_id,decision_digest,bank_digest,fee_part,earned_part,reason,attested):
    from . import campaign_finance_r65 as finance
    from .campaign_rules_r64 import text
    from .business_acquisition_m26a import process_campaign_settlement_safely, reconcile_campaign_refund_safely
    gate(actor);lock()
    if attested is not True:raise ValueError('Independent final recovery decision and bank review required')
    integer(original_id,1);integer(statement_id,1);reason=text(reason,240)
    invoice=finance.contract(identity)
    if invoice is None:raise ValueError('Direct invoice required')
    original=DomainEvent.objects.get(pk=original_id,kind=finance.POSTING)
    case=_original(invoice,original)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id);n=integer(line.signed_kobo,1)
    integer(fee_part,0,n);integer(earned_part,0,fee_part)
    check(actor,line.bank_reference,line.occurred_at,bank_digest)
    check(actor,'Reviewed final chargeback recovery decision',line.occurred_at,decision_digest)
    documents(decision_digest,bank_digest,original.payload['evidence'],invoice.payload['evidence'])
    if not FinanceAttachment.objects.filter(sha256=decision_digest,uploaded_by=actor).exists():raise ValueError('Owner-uploaded final decision required')
    key=finance.PREFIX+identity+':bank:'+str(line.pk)
    current,ops,last=finance.reconcile(invoice)
    old=DomainEvent.objects.filter(key=key,kind=finance.POSTING).first()
    if old:
        p=old.payload
        if (p.get('operation'),p.get('restores_posting'),p.get('decision_evidence'),p.get('evidence'),p.get('bucket',{}).get('fee') if isinstance(p.get('bucket'),dict) else None,p.get('bucket',{}).get('earned') if isinstance(p.get('bucket'),dict) else None,p.get('reason'))!=('chargeback_restore',original.pk,decision_digest,bank_digest,fee_part,earned_part,reason):raise ValueError('Conflicting recovery replay')
        process_campaign_settlement_safely(identity);reconcile_campaign_refund_safely(identity);return old
    if line.occurred_at<last or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Chronological unmatched positive bank credit required')
    finance.evidence(decision_digest);finance.evidence(bank_digest)
    prior=list(DomainEvent.objects.filter(kind=finance.POSTING,payload__campaign=identity).order_by('pk').values_list('pk',flat=True))
    allocation={'original':prior.index(original.pk),'fee':fee_part,'earned':earned_part}
    _,lines=list(project(invoice.payload['total_kobo'],invoice.payload['prize_kobo'],ops+[('chargeback_restore',n,allocation)]))[-1]
    journal=post_journal(reference=key,occurred_at=line.occurred_at,description='Reviewed direct campaign chargeback recovery',lines=lines)
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='campaign_chargeback_restore_r65',evidence_sha256=bank_digest,reviewed_by=actor)
    row=record_event(key=key,kind=finance.POSTING,payload={'campaign':identity,'invoice':invoice.pk,'operation':'chargeback_restore','amount_kobo':n,'bucket':allocation,'evidence':bank_digest,'decision_evidence':decision_digest,'restores_posting':original.pk,'restores_case':case.pk,'original_case_digest':case.event_digest,'journal':journal.pk,'movement':movement.pk,'winner':None,'occurred_at':line.occurred_at.isoformat(),'reason':reason,'actor':str(actor.pk)})
    finance.reconcile(invoice);process_campaign_settlement_safely(identity);reconcile_campaign_refund_safely(identity)
    return row
