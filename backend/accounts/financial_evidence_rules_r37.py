"""Exact evidence rules, independent of ORM/provider/network."""
import re
from cwic.finance_rules055k import reversal_parts, reversal_lines


def provider_fee(data, reference, gross):
    if not isinstance(data,dict) or data.get('reference')!=reference or data.get('domain')!='live' or data.get('currency')!='NGN' or data.get('status')!='success':
        raise ValueError('Provider transaction identity is not exact')
    if type(gross) is not int or gross<=0 or type(data.get('amount')) is not int or data['amount']!=gross:
        raise ValueError('Provider gross mismatch')
    fee=data.get('fees')
    if type(fee) is not int or not 0<=fee<gross:raise ValueError('Exact fee missing or invalid')
    return fee


def exact_fee_allocations(gross, fee, net, rows):
    if any(type(x) is not int for x in (gross,fee,net)) or not 0<net<=gross or fee<0 or gross!=fee+net:
        raise ValueError('Settlement totals invalid')
    if not 1<=len(rows)<=500:raise ValueError('Bounded itemisation required')
    result={};g=f=0
    for ident,amount,cost in rows:
        if any(type(x) is not int for x in (ident,amount,cost)) or ident<=0 or ident in result or not 0<=cost<amount:
            raise ValueError('Missing or invalid item fee')
        result[ident]=amount-cost;g+=amount;f+=cost
    if (g,f,sum(result.values()))!=(gross,fee,net):raise ValueError('Provider fees do not match original bank batch')
    return result


def refund_increment(gross, prior, cumulative, recognized):
    if any(type(v) is not int for v in (gross,prior,cumulative,recognized)) or not 0<=prior<=cumulative<=gross or gross<=0 or not 0<=recognized<=gross-prior:
        raise ValueError('Refund totals invalid or stale')
    delta=cumulative-prior
    if not delta:return []
    earned,deferred,_=reversal_parts(gross,prior,delta,recognized,0,0)
    return reversal_lines(delta,earned,deferred,0,False,'provider_clearing')


def exact_journal(actual,expected):
    if sorted(tuple(x) for x in actual)!=sorted(tuple(x) for x in expected):raise ValueError('Journal source lines conflict')
    return True


def order_identifiers(raw):
    # One order ID per line; no raw tokens, email, amount or guessed identity.
    if not isinstance(raw,str) or len(raw)>200000:raise ValueError('Bounded order inventory required')
    rows=[x.strip() for x in raw.splitlines() if x.strip()]
    if not 1<=len(rows)<=500 or len(set(rows))!=len(rows) or any(not re.fullmatch(r'GPA\.[A-Za-z0-9.\-]{1,100}',x) for x in rows):
        raise ValueError('Supply unique Google order IDs only, maximum 500')
    return rows
