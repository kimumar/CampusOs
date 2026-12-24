"""Exclusive bank or verified non-bank receipt identity for M15 advances."""
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent, BankMovement055m, JournalEntry
from cwic.finance055k import source_evidence


def zero_key(agreement,batch):
    return f'r87-zero-advance:{agreement}:{batch}'


def receipt_context(event):
    from .commercial_advance_r66 import ADVANCE
    from .campaign_settlement_r67 import BATCH
    from .grouped_m15_r72 import clearing_lines
    from types import SimpleNamespace
    p=event.payload
    if event.kind!=ADVANCE:raise ValueError('Invalid advance event')
    if p.get('movement') is not None:
        if p.get('zero_batch') is not None:raise ValueError('Conflicting advance sources')
        m=BankMovement055m.objects.select_related('statement').get(pk=p['movement'])
        if p['statement']!=m.statement_id:raise ValueError('Advance statement mismatch')
        return m.statement
    if not p.get('zero_batch'):raise ValueError('Advance has no valid receipt source')
    b=DomainEvent.objects.get(pk=p['zero_batch'],kind=BATCH)
    bp=b.payload;at=parse_datetime(bp['occurred_at']);k=zero_key(p['agreement'],b.pk)
    source_evidence(p['evidence'])
    if not at or p.get('statement') is not None or p.get('batch')!=b.pk or bp.get('zero_clearing') is not True or bp.get('movement') is not None or p['evidence']!=bp['evidence'] or p.get('receipt_at')!=bp['occurred_at'] or event.key!=k:raise ValueError('Invalid non-bank advance source')
    j=JournalEntry.objects.get(pk=p['allocation_journal'])
    if j.reference!=k or j.occurred_at!=at or BankMovement055m.objects.filter(journal=j).exists() or sorted(j.lines.values_list('account','debit_kobo','credit_kobo'))!=sorted(clearing_lines(p['amount_kobo'],p['provider_fee'])):raise ValueError('Invalid non-bank advance journal')
    return SimpleNamespace(occurred_at=at,bank_reference=b.key,pk=None)


def earned_for(agreement,event):
    from .models import CommercialSettlementM15
    p=event.payload
    if p.get('movement') is not None:
        return CommercialSettlementM15.objects.filter(agreement=agreement,movement_id=p['movement'],zero_advance__isnull=True).first()
    return CommercialSettlementM15.objects.filter(agreement=agreement,zero_advance=event,movement__isnull=True).first()


def settlement_context(row):
    if row.movement_id and not row.zero_advance_id:return row.movement.statement,row.movement.evidence_sha256
    if row.zero_advance_id and not row.movement_id:
        if row.zero_advance.payload['agreement']!=row.agreement_id:raise ValueError('Receipt agreement mismatch')
        return receipt_context(row.zero_advance),row.zero_advance.payload['evidence']
    raise ValueError('Invalid settlement source')
