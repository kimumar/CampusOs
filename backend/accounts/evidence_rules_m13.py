"""Exact-source evidence rules, with no cash effects or inferred historical eligibility."""
from .business_rules_m09 import integer

def exact_batch_net(provider, count, gross, net, *, itemised=False):
    integer(count,1,500);integer(gross,1);integer(net,1,gross)
    if provider not in ('google','paystack','opay'):raise ValueError('Unknown provider')
    if provider=='opay' and count!=1:raise ValueError('Only standalone OPay credits are accepted')
    if provider=='paystack' and count!=1 and gross!=net and itemised is not True:raise ValueError('Exact individual provider fee evidence required')
    return True

def chronological(rows):
    """Ordinal over supplied evidence only, not a claim that history is complete."""
    if len(rows)>1200:raise ValueError('History exceeds review bound')
    keys=set();ordered=[]
    for r in rows:
        key=(r['provider'],r['source_id']);integer(r['source_id'],1,2**63-1)
        if key in keys or key[0] not in ('paystack','google','opay'):raise ValueError('Duplicate or invalid source')
        keys.add(key);a,b,bank=r['service_start'],r['service_end'],r['bank_at']
        if any(x is None or x.utcoffset() is None for x in (a,b,bank)) or a>=b:raise ValueError('Missing service interval')
        integer(r['gross_kobo'],1);integer(r['net_kobo'],1,r['gross_kobo']);ordered.append(r)
    ordered.sort(key=lambda r:r['service_start'])
    if any(a['service_end']>b['service_start'] for a,b in zip(ordered,ordered[1:])):raise ValueError('Overlapping funded periods across providers')
    return [dict(r,evidence_ordinal=i) for i,r in enumerate(ordered,1)]
