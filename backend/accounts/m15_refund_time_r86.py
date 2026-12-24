"""Chronology across real bank debits and verified non-bank refund allocations."""
from django.utils.dateparse import parse_datetime

def refund_time(row):
    from .campaign_settlement_r67 import BATCH
    if row.movement_id and not row.zero_batch_id:return row.movement.statement.occurred_at
    if row.zero_batch_id and not row.movement_id and row.provider_case_id:
        b=row.zero_batch;p=b.payload
        at=parse_datetime(p['occurred_at'])
        if b.kind==BATCH and p.get('zero_clearing') is True and p.get('movement') is None and at and at.utcoffset() is not None:return at
    raise ValueError('Refund has no valid exclusive settlement source')

def no_later_refund(settlement,at):
    return all(refund_time(r)<=at for r in settlement.refunds.select_related('movement__statement','zero_batch'))

def has_earlier_refund(settlement,at):
    return any(refund_time(r)<=at for r in settlement.refunds.select_related('movement__statement','zero_batch'))
