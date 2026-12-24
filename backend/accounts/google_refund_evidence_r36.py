"""Append-only provider readback for post-settlement refunds; never moves money."""
from cwic.services import record_event
from .models import GoogleSettlementAllocationM01
from .policy_runtime_m09 import digest


def record_verified_refund(order):
    if not order.refund_kobo:return None
    allocation=GoogleSettlementAllocationM01.objects.filter(order=order).select_related('movement__statement').first()
    if allocation is None:return None
    if not 0<order.refund_kobo<=order.amount_kobo or allocation.gross_kobo!=order.amount_kobo:raise ValueError('Refund evidence amount conflict')
    value={'order':order.pk,'order_id':order.order_id,'allocation':allocation.pk,'movement':allocation.movement_id,'statement':allocation.movement.statement_id,'original_gross_kobo':allocation.gross_kobo,'original_bank_net_kobo':allocation.net_kobo,'provider_refund_kobo':order.refund_kobo,'provider_net_kobo':order.developer_net_kobo,'provider_tax_kobo':order.tax_kobo,'provider_state':order.state,'provider_event_at':order.event_at.isoformat()}
    return record_event(key='m13-google-refund:'+digest(value),kind='business.google_verified_refund_r36',payload=value)


def verified_refund_allocation(order,allocation):
    """Read-only reporting fallback: verify the immutable original bank posting
    and exact latest provider refund snapshot. Never used for new settlement.
    """
    from cwic.models import DomainEvent,JournalEntry
    from .google_tax_evidence_r45 import explicit_zero_tax
    if not order.refund_kobo or not explicit_zero_tax(order,refund=True):return False
    movement=allocation.movement;line=movement.statement
    if allocation.order_id!=order.pk or allocation.gross_kobo!=order.amount_kobo or not 0<order.refund_kobo<=order.amount_kobo or movement.kind!='google_settlement_m01' or order.state not in ('REFUNDED','PARTIALLY_REFUNDED'):return False
    value={'order':order.pk,'order_id':order.order_id,'allocation':allocation.pk,'movement':movement.pk,'statement':line.pk,'original_gross_kobo':allocation.gross_kobo,'original_bank_net_kobo':allocation.net_kobo,'provider_refund_kobo':order.refund_kobo,'provider_net_kobo':order.developer_net_kobo,'provider_tax_kobo':order.tax_kobo,'provider_state':order.state,'provider_event_at':order.event_at.isoformat()}
    if not DomainEvent.objects.filter(key='m13-google-refund:'+digest(value),kind='business.google_verified_refund_r36',payload=value).exists():return False
    rows=list(GoogleSettlementAllocationM01.objects.filter(movement=movement).order_by('order_id')[:501])
    if not 1<=len(rows)<=500:return False
    from .google_netted_settlement_r45 import verify_posting
    from django.core.exceptions import ObjectDoesNotExist
    try:verify_posting(movement,rows)
    except (ValueError,TypeError,KeyError,ObjectDoesNotExist):return False
    source=JournalEntry.objects.filter(reference=f'google-order:{order.pk}',occurred_at=line.occurred_at).first()
    return bool(source and sorted(source.lines.values_list('account','debit_kobo','credit_kobo'))==sorted([('provider_clearing',allocation.gross_kobo,0),('deferred_revenue',0,allocation.gross_kobo)]))
