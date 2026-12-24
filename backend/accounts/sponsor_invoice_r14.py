"""Evidence-backed collections and credit notes; gated separately, no bank API."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from cwic.models import DomainEvent, BankStatementLine, BankMovement055m, JournalEntry, FinanceAttachment
from cwic.services import post_journal, record_event
from cwic.accounting055m import unmatched
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from .models import SponsorshipAgreementM05 as Agreement
from .sponsorship_rules_m05 import contract_total, monthly_end
from .sponsor_invoice_rules_r14 import collect,unused_return

COLLECTION='finance.sponsor_installment_r14'
RETURN='finance.sponsor_credit_note_r14'

def gate(actor):
    from .sponsorship_m05 import require_enabled
    require_enabled(actor)
    if not getattr(settings,'CW_M15_SPONSOR_INSTALLMENTS_ENABLED',False):raise ValueError('New sponsorship accounting is disabled')

def installments(row):
    from . import opay_grouped_sponsor_r351 as grouped
    if row.grouped_funding or grouped.events(row).exists():
        if DomainEvent.objects.filter(kind=COLLECTION,payload__agreement=row.pk).exists():raise ValueError('Mixed sponsorship funding routes')
        return grouped.collected(row)
    # Each legacy movement is unique at DB level. Verify original immutable journal and
    # statement amounts rather than trusting a projected event amount.
    events=list(DomainEvent.objects.filter(kind=COLLECTION,payload__agreement=row.pk).order_by('pk')[:1001])
    if len(events)>1000:raise ValueError('Too many installment records; reconcile manually')
    total=0;seen=set()
    for e in events:
        m=BankMovement055m.objects.select_related('statement','journal').get(pk=e.payload['movement'])
        n=m.statement.signed_kobo
        source_evidence(m.evidence_sha256)
        if e.key!=m.journal.reference or m.evidence_sha256==row.contract_evidence or m.statement.occurred_at<row.created_at or m.pk in seen or m.kind!='sponsor_installment_r14' or n<=0 or m.journal.reference!=f'sponsor-installment:{row.pk}:{m.statement_id}' or sorted(m.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted([('bank',n,0),('deferred_revenue',0,n)]):raise ValueError('Installment reconciliation conflict')
        total+=n;seen.add(m.pk)
    if row.movement_id and row.movement_id not in seen:
        m=row.movement;n=m.statement.signed_kobo
        source_evidence(m.evidence_sha256)
        from .opay_sponsor_m51a import proof
        reviewed=proof(row,m.statement,m.evidence_sha256)
        expected=reviewed[1] if reviewed is not None else [('bank',n,0),('deferred_revenue',0,n)]
        n=reviewed[0] if reviewed is not None else n
        if m.journal.reference!=f'sponsorship-funding:{row.pk}' or m.evidence_sha256==row.contract_evidence or m.statement.occurred_at<row.created_at or m.kind!='sponsor_funding_m05' or n!=contract_total(row.seat_count,row.unit_kobo) or sorted(m.journal.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(expected):raise ValueError('Legacy funding reconciliation conflict')
        total+=n
    if row.movement_id and row.movement_id in seen and total!=contract_total(row.seat_count,row.unit_kobo):raise ValueError('Activated installment balance is incomplete')
    if total>contract_total(row.seat_count,row.unit_kobo):raise ValueError('Collected more than contract')
    return total

def has_installments(row):
    from .opay_grouped_sponsor_r351 import events
    return row.grouped_funding or events(row).exists() or DomainEvent.objects.filter(kind=COLLECTION,payload__agreement=row.pk).exists()

def _line(actor,row,statement_id,evidence):
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    check(actor,line.bank_reference,line.occurred_at,evidence)
    FinanceAttachment.objects.select_for_update().get(sha256=evidence)
    source_evidence(evidence);source_evidence(row.contract_evidence)
    from .sponsorship_accounting_r38 import RECOGNITION,REFUND
    if DomainEvent.objects.filter(kind__in=(RECOGNITION,REFUND),payload__evidence=evidence).exists():raise ValueError('Independent evidence already allocated')
    if evidence==row.contract_evidence or line.occurred_at<row.created_at or BankMovement055m.objects.filter(evidence_sha256=evidence).exists() or not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():raise ValueError('Independent unmatched statement and evidence required')
    return line

@transaction.atomic
def receive(actor,agreement_id,statement_id,evidence):
    gate(actor);
    from .commercial_collection_m15 import lock
    lock();row=Agreement.objects.select_for_update().get(pk=agreement_id)
    from .opay_sponsor_m51a import block_alternative
    block_alternative(row)
    if row.state!='draft' or row.movement_id or not row.sponsor.active:raise ValueError('Draft agreement required')
    from .invoices_m15_r12 import check_funding
    check_funding(row)
    if not DomainEvent.objects.filter(key=f'r12-invoice:{row.pk}').exists():raise ValueError('Issue invoice first')
    if DomainEvent.objects.filter(kind='finance.sponsor_renewal_draft',payload__agreement=row.pk).exists():raise ValueError('Renewals remain on legacy funding path pending overlap acceptance')
    received=installments(row)
    line=_line(actor,row,statement_id,evidence)
    lines,complete=collect(contract_total(row.seat_count,row.unit_kobo),received,line.signed_kobo)
    j=post_journal(reference=f'sponsor-installment:{row.pk}:{line.pk}',occurred_at=line.occurred_at,description='Reviewed sponsorship collection',lines=lines)
    m=BankMovement055m.objects.create(statement=line,journal=j,kind='sponsor_installment_r14',evidence_sha256=evidence,reviewed_by=actor)
    record_event(key=f'sponsor-installment:{row.pk}:{line.pk}',kind=COLLECTION,payload={'agreement':row.pk,'movement':m.pk,'actor':str(actor.pk)})
    if complete:
        row.movement=m;row.state='active';row.starts_at=timezone.now();row.ends_at=monthly_end(row.starts_at)
        row.save(update_fields=['movement','state','starts_at','ends_at'])
        record_event(key=f'sponsor:funded:{row.pk}',kind='finance.sponsor_funded',payload={'agreement':row.pk,'movement':m.pk,'actor':str(actor.pk)})
    return m

def returned(row):
    """Validate each recorded return against its original bank movement and event.
    Reject orphan/tampered journals instead of trusting a summed credit line."""
    from django.db.models import Q
    prefixes={f'sponsorship-unused-return:{row.pk}':('sponsor_unused_return_m05','finance.sponsor_unused_return',f'sponsor:unused-return:{row.pk}'),
              f'sponsorship-partial-return:{row.pk}:':('sponsor_partial_return','finance.sponsor_partial_unused_return',f'sponsor:partial-return:{row.pk}:'),
              f'sponsor-credit-note:{row.pk}:':('sponsor_credit_note_r14',RETURN,f'sponsor-credit-note:{row.pk}:')}
    journals=JournalEntry.objects.filter(Q(reference=f'sponsorship-unused-return:{row.pk}')|Q(reference__startswith=f'sponsorship-partial-return:{row.pk}:')|Q(reference__startswith=f'sponsor-credit-note:{row.pk}:')).order_by('pk')
    seen=set();total=0
    for j in journals:
        movement=BankMovement055m.objects.select_related('statement').filter(journal=j).first()
        if movement is None:raise ValueError('Sponsorship return journal lacks bank movement')
        statement=movement.statement;n=-statement.signed_kobo
        if j.reference==f'sponsorship-unused-return:{row.pk}':
            kind,event_kind,event_key=prefixes[j.reference]
        else:
            prefix=next((p for p in prefixes if p.endswith(':') and j.reference==p+str(statement.pk)),None)
            if prefix is None:raise ValueError('Sponsorship return reference mismatch')
            kind,event_kind,event_prefix=prefixes[prefix];event_key=event_prefix+str(statement.pk)
        event=DomainEvent.objects.filter(key=event_key,kind=event_kind).first()
        source_evidence(movement.evidence_sha256)
        if (event is None or event.payload.get('agreement')!=row.pk or event.payload.get('movement')!=movement.pk
                or event.payload.get('amount_kobo',n)!=n or event.payload.get('evidence',movement.evidence_sha256)!=movement.evidence_sha256
                or movement.pk in seen or movement.kind!=kind or n<=0 or movement.evidence_sha256==row.contract_evidence
                or statement.occurred_at<row.created_at or (row.movement_id and statement.occurred_at<row.movement.statement.occurred_at)
                or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted([('deferred_revenue',n,0),('bank',0,n)])):
            raise ValueError('Sponsorship return evidence conflict')
        from .opay_sponsor_reversal_m51a import require_debit
        require_debit(row,statement,movement.evidence_sha256,event.payload.get('opay_case'),'unused')
        seen.add(movement.pk);total+=n
    events=DomainEvent.objects.filter(kind__in=('finance.sponsor_unused_return','finance.sponsor_partial_unused_return',RETURN),payload__agreement=row.pk)
    event_movements=[e.payload.get('movement') for e in events]
    if len(event_movements)!=len(seen) or set(event_movements)!=seen or total>installments(row):
        raise ValueError('Sponsorship return inventory or funding conflict')
    return total

@transaction.atomic
def credit_note(actor,agreement_id,statement_id,evidence,reason,*,opay_case=None):
    gate(actor);
    from .commercial_collection_m15 import lock
    lock();row=Agreement.objects.select_for_update().get(pk=agreement_id)
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Reviewed credit note reason required')
    if row.state!='revoked' and not(row.state=='active' and row.ends_at and row.ends_at<=timezone.now()):raise ValueError('Cancel draft or end service before recording return')
    invoice=DomainEvent.objects.get(key=f'r12-invoice:{row.pk}')
    if invoice.payload['amount_kobo']!=contract_total(row.seat_count,row.unit_kobo):raise ValueError('Frozen invoice amount differs from current agreement')
    line=_line(actor,row,statement_id,evidence)
    from .opay_sponsor_reversal_m51a import require_debit
    require_debit(row,line,evidence,opay_case,'unused',posting=True)
    received=installments(row);previous=returned(row)
    from .sponsorship_accounting_r38 import balances
    recognized,consumed_refunded=balances(row)
    if received-previous-recognized < -line.signed_kobo:raise ValueError('Return exceeds remaining deferred advance')
    if row.movement_id and line.occurred_at<row.movement.statement.occurred_at:raise ValueError('Return predates final funding')
    # Do not accept returns dated before any installment.
    if BankMovement055m.objects.filter(journal__reference__startswith=f'sponsor-installment:{row.pk}:',statement__occurred_at__gt=line.occurred_at).exists():raise ValueError('Return predates collection')
    lines=unused_return(contract_total(row.seat_count,row.unit_kobo),received,row.seats.count(),row.unit_kobo,previous,line.signed_kobo)
    j=post_journal(reference=f'sponsor-credit-note:{row.pk}:{line.pk}',occurred_at=line.occurred_at,description='Reviewed return of unallocated sponsorship advance',lines=lines)
    m=BankMovement055m.objects.create(statement=line,journal=j,kind='sponsor_credit_note_r14',evidence_sha256=evidence,reviewed_by=actor)
    return record_event(key=f'sponsor-credit-note:{row.pk}:{line.pk}',kind=RETURN,payload={'agreement':row.pk,'invoice':invoice.pk,'movement':m.pk,'amount_kobo':-line.signed_kobo,'reason':reason.strip(),'actor':str(actor.pk),**({'opay_case':opay_case} if opay_case else {})})
