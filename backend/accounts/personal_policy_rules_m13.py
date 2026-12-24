"""Prospective personal commissions for the currently supported NGN billing profile."""
from .business_rules_m09 import validate, commission, integer


def supported_policy(config):
    p=validate(config)
    for kind in (False,True):
        for i in range(1,121):
            gross=(p['intro_price_kobo'] if p['intro_enabled'] and i==1 else p['monthly_price_kobo'])
            if commission(p,i,kind)>gross:
                raise ValueError('Commission exceeds the configured gross price for its paid period')
    return p


def chronological_periods(rows, bound_at):
    if bound_at is None or bound_at.utcoffset() is None or not rows or len(rows)>1200:
        raise ValueError('Invalid history boundary')
    keys=set();ordered=[]
    for provider,source,start,end,amount in rows:
        key=(provider,source)
        integer(source,1,2**63-1)
        if provider not in ('paystack','google','opay') or key in keys:raise ValueError('Duplicate or unknown payment source')
        if any(t is None or t.utcoffset() is None for t in (start,end)) or not bound_at<=start<end:raise ValueError('Invalid funded service interval')
        integer(amount,1);keys.add(key);ordered.append((provider,source,start,end,amount))
    ordered.sort(key=lambda r:r[2])
    if any(a[3]>b[2] for a,b in zip(ordered,ordered[1:])):raise ValueError('Overlapping paid periods')
    # Amount is accepted only from the already provider-verified source row.
    # Legacy subscribers may remain on historical price cohorts after a new
    # provider price is published; do not reprice their old paid periods.
    return {r[:2]:i for i,r in enumerate(ordered,1)}


def amount_for(config,kind,ordinal):
    if kind not in ('ordinary','ambassador'):raise ValueError('Unknown reward policy class')
    return commission(supported_policy(config),ordinal,kind=='ambassador')
