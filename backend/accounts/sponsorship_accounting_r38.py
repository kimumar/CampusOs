"""Owner-attested individual contract adjustments. No automated refunds or payouts."""
from django.db import transaction
from django.utils import timezone
from cwic.models import DomainEvent,JournalEntry,BankMovement055m,FinanceAttachment
from cwic.services import post_journal,record_event
from cwic.finance055k import source_evidence
from .commercial_collection_m15 import lock
from .sponsor_invoice_r14 import gate,installments,returned,_line
from .models import SponsorshipAgreementM05 as Agreement
from .sponsorship_accounting_rules_r38 import recognition_lines,consumed_return_lines,validate_sponsor_balances

RECOGNITION='finance.sponsor_service_recognition_r38'
REFUND='finance.sponsor_consumed_return_r38'

def _journal(reference,lines):
    j=JournalEntry.objects.get(reference=reference)
    if sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(lines):raise ValueError('Sponsorship journal evidence conflict')
    return j

def balances(row):
    recognized=refunded=0
    for e in DomainEvent.objects.filter(kind__in=(RECOGNITION,REFUND),payload__agreement=row.pk).order_by('pk'):
        n=e.payload['amount_kobo']
        source_evidence(e.payload['evidence'])
        if e.payload.get('evidence')==row.contract_evidence:raise ValueError('Independent sponsorship evidence required')
        if e.kind==RECOGNITION:
            if e.key!=f"sponsor-service-r38:{row.pk}:{e.payload['evidence']}":raise ValueError('Recognition reference mismatch')
            if type(n) is not int or n<=0:raise ValueError('Invalid recognition evidence')
            _journal(e.key,[('deferred_revenue',n,0),('commercial_revenue',0,n)]);recognized+=n
        else:
            j=_journal(e.key,consumed_return_lines(recognized,refunded,n))
            m=BankMovement055m.objects.select_related('statement').get(pk=e.payload['movement'])
            if e.key!=f'sponsor-consumed-return-r38:{row.pk}:{m.statement_id}' or m.statement.occurred_at<row.created_at or (row.movement_id and m.statement.occurred_at<row.movement.statement.occurred_at) or m.journal_id!=j.pk or m.kind!='sponsor_consumed_return_r38' or m.statement.signed_kobo!=-n or m.evidence_sha256!=e.payload['evidence']:raise ValueError('Sponsorship return evidence conflict')
            from .opay_sponsor_reversal_m51a import require_debit
            require_debit(row,m.statement,m.evidence_sha256,e.payload.get('opay_case'),'consumed')
            refunded+=n
    validate_sponsor_balances(installments(row),returned(row),recognized,refunded,row.seats.count()*row.unit_kobo)
    return recognized,refunded

def _evidence(row,evidence):
    source_evidence(evidence);source_evidence(row.contract_evidence)
    FinanceAttachment.objects.select_for_update().get(sha256=evidence)
    if evidence==row.contract_evidence:raise ValueError('Independent delivery or refund evidence required')

def _ready(actor,agreement_id,reason,attested):
    gate(actor);lock()
    if attested is not True or not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Explicit signed contract and service review required')
    row=Agreement.objects.select_for_update().get(pk=agreement_id)
    if not row.movement_id or not row.ends_at or not (row.state=='revoked' or row.ends_at<=timezone.now()):raise ValueError('Funded, ended or revoked agreement required')
    return row

@transaction.atomic
def recognize(actor,agreement_id,amount,evidence,reason,attested):
    row=_ready(actor,agreement_id,reason,attested);_evidence(row,evidence)
    from .opay_sponsor_m51a import require_delivery
    require_delivery(row)
    key=f'sponsor-service-r38:{row.pk}:{evidence}'
    old=DomainEvent.objects.filter(key=key).first()
    recognized,refunded=balances(row)
    if old:
        if old.kind!=RECOGNITION or old.payload['amount_kobo']!=amount or old.payload['reason']!=reason.strip():raise ValueError('Recognition replay conflict')
        return old
    if BankMovement055m.objects.filter(evidence_sha256=evidence).exists() or DomainEvent.objects.filter(kind__in=(RECOGNITION,REFUND),payload__evidence=evidence).exists():raise ValueError('Evidence already allocated')
    from .campaign_finance_r65 import evidence as unallocated_evidence
    unallocated_evidence(evidence)
    # Explicit signed case review, capped by ever-allocated seats. No time or refund policy inferred.
    lines=recognition_lines(installments(row),returned(row),row.seats.count()*row.unit_kobo,recognized,amount)
    post_journal(reference=key,occurred_at=timezone.now(),description='Reviewed delivered sponsorship service',lines=lines)
    return record_event(key=key,kind=RECOGNITION,payload={'agreement':row.pk,'amount_kobo':amount,'evidence':evidence,'reason':reason.strip(),'actor':str(actor.pk)})

@transaction.atomic
def consumed_refund(actor,agreement_id,statement_id,evidence,reason,attested,*,opay_case=None):
    row=_ready(actor,agreement_id,reason,attested);_evidence(row,evidence)
    key=f'sponsor-consumed-return-r38:{row.pk}:{statement_id}'
    recognized,refunded=balances(row)
    old=DomainEvent.objects.filter(key=key).first()
    if old:
        if old.kind!=REFUND or old.payload['evidence']!=evidence or old.payload['reason']!=reason.strip() or old.payload.get('opay_case')!=opay_case:raise ValueError('Consumed return replay conflict')
        return old
    if DomainEvent.objects.filter(kind__in=(RECOGNITION,REFUND),payload__evidence=evidence).exists():raise ValueError('Evidence already allocated')
    line=_line(actor,row,statement_id,evidence)
    from .opay_sponsor_reversal_m51a import require_debit
    require_debit(row,line,evidence,opay_case,'consumed',posting=True)
    if line.occurred_at<row.movement.statement.occurred_at:raise ValueError('Return predates funding')
    amount=-line.signed_kobo
    lines=consumed_return_lines(recognized,refunded,amount)
    if returned(row)+refunded+amount>installments(row):raise ValueError('Total return exceeds funding')
    # Current accounting date for the recognized service adjustment; bank statement remains immutable.
    j=post_journal(reference=key,occurred_at=line.occurred_at,description='Reviewed consumed sponsorship service refund',lines=lines)
    m=BankMovement055m.objects.create(statement=line,journal=j,kind='sponsor_consumed_return_r38',evidence_sha256=evidence,reviewed_by=actor)
    return record_event(key=key,kind=REFUND,payload={'agreement':row.pk,'amount_kobo':amount,'evidence':evidence,'movement':m.pk,'reason':reason.strip(),'actor':str(actor.pk),**({'opay_case':opay_case} if opay_case else {})})
