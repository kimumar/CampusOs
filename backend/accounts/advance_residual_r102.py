"""Exact integer-kobo projection for a once-recognized advance receipt.
Prior unearned returns reduce deferred revenue, not earned revenue. The original
verified processing fee is retained as a cost; never assume a provider fee refund.
"""
from .business_rules_m09 import integer


def residual(gross, prior_returns, fee=0):
    integer(gross,1);integer(fee,0,gross-1)
    total=0
    for amount in prior_returns:
        total+=integer(amount,1,gross)
        if total>gross:raise ValueError('Unearned returns exceed original receipt')
    return gross-total


def recognition_amount(gross, prior_returns, fee, requested):
    remaining=residual(gross,prior_returns,fee)
    integer(requested,1)
    if requested!=remaining or remaining<=fee:
        raise ValueError('Exact positive remaining advance after original provider fee required')
    return remaining


def totals(received, unearned_returns, recognized, earned_refunds):
    for value in (received,unearned_returns,recognized,earned_refunds):integer(value,0)
    if unearned_returns+recognized>received or earned_refunds>recognized:
        raise ValueError('Advance recognition or refund exceeds receipt')
    return {'received':received,'returned':unearned_returns+earned_refunds,
            'recognized':recognized,'unearned_returned':unearned_returns,
            'earned_refunded':earned_refunds,'deferred':received-unearned_returns-recognized,
            'net_recognized':recognized-earned_refunds}
