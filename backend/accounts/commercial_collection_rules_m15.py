"""Exact integer-kobo commercial collection and refund rules."""
from .business_rules_m09 import integer,percent,COMMERCIAL
SUPPORTED=COMMERCIAL


def collection_lines(amount,rate,eligible_net=None):
    integer(amount,1);eligible=amount if eligible_net is None else integer(eligible_net,1)
    integer(rate,0,10000)
    if eligible>amount:raise ValueError('Eligible net cannot exceed gross collection')
    reward=percent(eligible,rate)
    lines=[('bank',amount,0),('commercial_revenue',0,amount)]
    if reward:lines.extend([('commission_expense',reward,0),('ambassador_payable',0,reward)])
    return reward,lines


def refund_lines(gross,reward,prior,prior_reward,amount,paid_kobo=0):
    for n in (gross,reward,prior,prior_reward,amount,paid_kobo):integer(n)
    if not gross or not amount or reward>gross or prior+amount>gross or prior_reward!=reward*prior//gross:raise ValueError('Invalid cumulative refund evidence')
    reverse=reward*(prior+amount)//gross-prior_reward
    if paid_kobo>reverse:raise ValueError('Paid commission exposure exceeds reversal')
    lines=[('commercial_revenue',amount,0),('bank',0,amount)]
    paid=min(reverse,paid_kobo);unpaid=reverse-paid
    if paid:lines.append(('ambassador_receivable',paid,0))
    if unpaid:lines.append(('ambassador_payable',unpaid,0))
    if reverse:lines.append(('commission_expense',0,reverse))
    return reverse,lines
