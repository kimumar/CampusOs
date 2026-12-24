"""Exact non-bank clearing. A zero payout must not post a zero bank journal."""
from .campaign_provider_batch_r68 import match


def verify(snapshot, receipts, links):
    if not isinstance(snapshot, dict) or type(snapshot.get('net')) is not int or snapshot['net'] != 0 or not snapshot.get('deducted') or not receipts or not links:
        raise ValueError('Exact nonempty zero payout and deductions required')
    return match(snapshot, receipts, 0, deductions=links)
