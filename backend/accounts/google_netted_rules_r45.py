"""Exact NGN Google payout with previously posted principal-only deductions."""
from .commerce_closure_rules_m01 import settlement_total


def settlement_posting(allocations, gross, bank, deductions):
    if type(gross) is not int or gross <= 0 or type(bank) is not int or bank == 0:
        raise ValueError('Positive exact gross and nonzero actual bank movement required')
    if type(deductions) is not list or len(deductions) > 500:
        raise ValueError('Bounded refund deductions required')
    ids = set()
    total = 0
    for ident, amount in deductions:
        if type(ident) is not int or ident <= 0 or ident in ids or type(amount) is not int or amount <= 0:
            raise ValueError('Duplicate or invalid Google refund deduction')
        ids.add(ident)
        total += amount
    net = settlement_total(allocations, bank + total)
    if net > gross:
        raise ValueError('Google net exceeds gross')
    lines = ([('bank', bank, 0)] if bank > 0 else [('bank', 0, -bank)]) + [('provider_clearing', 0, gross)]
    if gross > net:
        lines.append(('processing_expense', gross - net, 0))
    if total:
        # Previously posted refund principal credited provider clearing. This
        # debit clears that exact liability, not an additional revenue reversal.
        lines.append(('provider_clearing', total, 0))
    return lines, total
