"""Pure exact minor-unit allocations for reviewed commercial Paystack batches."""
from .business_rules_m09 import integer


def allocation(gross, fee, prior, amount):
    integer(gross,1);integer(fee,0,gross-1);integer(prior,0,gross);integer(amount,1,gross)
    if prior+amount>gross:raise ValueError('Provider receipt allocation exceeds gross')
    allocated_fee=fee*(prior+amount)//gross-fee*prior//gross
    if allocated_fee>=amount:raise ValueError('Allocation must have positive net bank credit')
    return allocated_fee


def batch_lines(net, allocations, deducted=0):
    integer(net,-10**12,10**12)
    if not net:raise ValueError("Zero payout has no bank movement")
    if (not allocations and not deducted) or len(allocations)>100:raise ValueError('One to 100 allocations required')
    seen=set();expected=0
    for identity, gross, fee in allocations:
        if not isinstance(identity,str) or not identity or identity in seen:raise ValueError('Unique invoice allocation required')
        seen.add(identity);integer(gross,1);integer(fee,0,gross-1);expected+=gross-fee
    integer(deducted,0)
    if expected-deducted!=net:raise ValueError('Bank net does not match allocated provider receipts')
    return [('bank',net,0),('provider_clearing',0,net)] if net>0 else [('provider_clearing',-net,0),('bank',0,-net)]


def return_amount(original, prior, debit):
    integer(original,1);integer(prior,0,original)
    if type(debit) is not int or debit>=0 or -debit>original-prior:raise ValueError('Return exceeds remaining unearned advance')
    return -debit
