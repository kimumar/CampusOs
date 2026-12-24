"""Restricted sponsor funds are never commissionable proceeds."""
from .business_rules_m09 import integer


def projection(cap, events, awards):
    integer(cap,0);funded=paid=returned=0;settled=set()
    for winner,amount in awards.items():integer(amount,1)
    for op,amount,winner in events:
        integer(amount,1)
        if op=='fund':
            if winner or paid or returned or funded+amount>cap:raise ValueError('Reserve funding conflict')
            funded+=amount;lines=[('bank',amount,0),('deferred_revenue',0,amount)]
        elif op=='pay':
            if funded!=cap or winner in settled or awards.get(winner)!=amount or paid+returned+amount>funded:raise ValueError('Invalid reserved award payment')
            paid+=amount;settled.add(winner);lines=[('deferred_revenue',amount,0),('bank',0,amount)]
        elif op=='return':
            if winner or returned+amount+sum(awards.values())>funded:raise ValueError('Return consumes committed prize funding')
            returned+=amount;lines=[('deferred_revenue',amount,0),('bank',0,amount)]
        else:raise ValueError('Unknown prize movement')
        yield lines
    if sum(awards.values())+returned>funded:raise ValueError('Awards exceed collected reserve')
    return


def advance_lines(gross,fee):
    integer(gross,1);integer(fee,0,gross-1)
    return [('bank',gross-fee,0),('deferred_revenue',0,gross)]+([('processing_expense',fee,0)] if fee else [])
