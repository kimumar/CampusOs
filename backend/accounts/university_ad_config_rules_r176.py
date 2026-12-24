"""Prospective university-ad policy, pure validation and immutable quote arithmetic."""
from copy import deepcopy
DEFAULT={'base_kobo':700000,'additional_unit_kobo':200000,'days':5,'initial_kobo':200000,'renewal_bps':2500,'renewal_limit':4}

def validate(raw):
    if type(raw) is not dict or set(raw)!=set(DEFAULT):raise ValueError('Complete university ad policy required')
    for key,lo,hi in [('base_kobo',1,10**9),('additional_unit_kobo',0,10**9),('days',1,365),('initial_kobo',0,10**9),('renewal_bps',0,10000),('renewal_limit',0,120)]:
        if type(raw[key]) is not int or not lo<=raw[key]<=hi:raise ValueError('Invalid '+key)
    if raw['initial_kobo']>raw['base_kobo']:raise ValueError('Initial commission exceeds minimum advertisement price')
    return deepcopy(raw)

def amount(config,count):
    p=validate(config)
    if type(count) is not int or not 1<=count<=1000:raise ValueError('Invalid institution count')
    return p['base_kobo']+(count-1)*p['additional_unit_kobo']

def commission(config,gross,ordinal):
    p=validate(config)
    if type(gross) is not int or gross<=0 or type(ordinal) is not int or ordinal<1:raise ValueError('Invalid settled payment')
    if ordinal==1:
        if gross<p['initial_kobo']:raise ValueError('Initial commission exceeds gross')
        return p['initial_kobo'],'initial'
    if ordinal<=p['renewal_limit']+1:return gross*p['renewal_bps']//10000,'renewal'
    return 0,'cap_exhausted'

def remaining(config,ordinal):
    if type(ordinal) is not int or ordinal<1:raise ValueError('Invalid ordinal')
    return max(0,validate(config)['renewal_limit']+1-ordinal)
