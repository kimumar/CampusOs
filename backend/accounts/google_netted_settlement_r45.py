"""Google-only exact principal netting, shared by posting and downstream readers.
No fee credits, tax liability, FX, proration, or money movement is inferred.
"""
from .google_netted_rules_r45 import settlement_posting
from .financial_evidence_rules_r37 import exact_journal

ITEM_KIND = 'finance.google_refund_bank_item_r37'
SETTLEMENT_KIND = 'finance.google_settlement_reviewed'


def refund_items(ids, line, *, existing_movement=None, incoming=()):
    from django.utils import timezone
    from django.utils.dateparse import parse_datetime
    from cwic.models import DomainEvent, JournalEntry
    from .models import GoogleOrderM01, GoogleSettlementAllocationM01
    from .google_refund_accounting_r37 import KIND, _prior
    if type(ids) is not list or len(ids) > 500 or any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Unique Google refund principal event IDs required')
    events = list(DomainEvent.objects.filter(pk__in=ids, kind=KIND).order_by('pk'))
    if len(events) != len(ids):
        raise ValueError('Unknown Google refund principal event')
    result = []
    for event in events:
        p = event.payload
        order = GoogleOrderM01.objects.select_related('purchase__receipt').get(pk=p['order'])
        allocation = GoogleSettlementAllocationM01.objects.select_related('movement__statement').get(order=order)
        if (order.pk in incoming or order.purchase.receipt.sandbox or order.purchase.receipt.provider != 'google' or order.tax_kobo or
                allocation.movement.kind != 'google_settlement_m01' or allocation.movement.statement.occurred_at > line.occurred_at or
                allocation.movement.statement_id == line.pk):
            raise ValueError('Nonqualifying original refund allocation')
        _prior(order, allocation)  # verifies full principal chain and exact journal lines
        economic = parse_datetime(p['provider_event_at'])
        if economic is None or timezone.is_naive(economic) or not allocation.movement.statement.occurred_at <= economic <= line.occurred_at:
            raise ValueError('Google refund chronology conflicts with payout')
        if not DomainEvent.objects.filter(kind='business.google_verified_refund_r36', payload__order=order.pk,
                payload__allocation=allocation.pk, payload__provider_refund_kobo=p['cumulative_kobo'],
                payload__provider_event_at=p['provider_event_at'], payload__provider_tax_kobo=0).exists():
            raise ValueError('Exact historical provider refund snapshot missing')
        # Check original receipt posting before reusing its principal reversal.
        original = JournalEntry.objects.get(reference=f'google-order:{order.pk}', occurred_at=allocation.movement.statement.occurred_at)
        exact_journal(original.lines.values_list('account','debit_kobo','credit_kobo'), [('provider_clearing',allocation.gross_kobo,0),('deferred_revenue',0,allocation.gross_kobo)])
        item = DomainEvent.objects.filter(key=f'm14-google-refund-bank-item:{event.pk}').first()
        if existing_movement is None:
            if item is not None:
                raise ValueError('Google refund already matched to a bank movement')
        elif item is None or item.kind != ITEM_KIND or item.payload != {'event':event.pk,'movement':existing_movement.pk}:
            raise ValueError('Google refund deduction link missing or changed')
        result.append((event.pk,p['cumulative_kobo']-p['prior_kobo']))
    return result


def verify_posting(movement, rows):
    """Revalidate original bank allocation including optional principal netting."""
    from cwic.models import DomainEvent
    from django.utils import timezone
    line = movement.statement
    if movement.kind != 'google_settlement_m01' or not 1 <= len(rows) <= 500 or line.occurred_at > timezone.now():
        raise ValueError('Nonqualifying Google bank movement')
    if any(r.movement_id != movement.pk or type(r.gross_kobo) is not int or type(r.net_kobo) is not int or not 0 < r.net_kobo <= r.gross_kobo for r in rows):
        raise ValueError('Invalid original Google order allocation')
    ids = sorted(r.order_id for r in rows)
    event = DomainEvent.objects.get(key=f'google-settlement:{line.pk}',kind=SETTLEMENT_KIND)
    payload = event.payload
    refund_ids = payload.get('refund_events', [])
    if not isinstance(refund_ids,list) or refund_ids != sorted(refund_ids):
        raise ValueError('Invalid Google deduction inventory')
    deductions = refund_items(refund_ids,line,existing_movement=movement,incoming=ids)
    lines,total = settlement_posting([(r.order_id,r.net_kobo) for r in rows],sum(r.gross_kobo for r in rows),line.signed_kobo,deductions)
    expected = {'movement':movement.pk,'orders':ids,'net_kobo':line.signed_kobo,'evidence':movement.evidence_sha256}
    if refund_ids:
        expected.update(refund_events=refund_ids,refund_deduction_kobo=total)
    if payload != expected:
        raise ValueError('Google settlement event identity conflict')
    journal = movement.journal
    if journal.reference != f'google-settlement:{line.pk}' or journal.occurred_at != line.occurred_at:
        raise ValueError('Google settlement journal identity conflict')
    exact_journal(journal.lines.values_list('account','debit_kobo','credit_kobo'),lines)
    return total


def validated_deduction(movement, rows):
    """Existing ordinary zero-deduction reader compatibility; netted batches must prove every item."""
    from cwic.models import DomainEvent
    event=DomainEvent.objects.filter(key=f'google-settlement:{movement.statement_id}').first()
    if event and isinstance(event.payload,dict) and ('refund_events' in event.payload or 'refund_deduction_kobo' in event.payload):
        return verify_posting(movement,rows)
    return 0
