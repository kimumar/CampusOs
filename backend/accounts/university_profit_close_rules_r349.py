"""Downstream OWNER1 close arithmetic; input must come from accepted source evidence.

No source eligibility, shared-cost weights, reserves or beneficiary shares are
inferred here. The caller must establish independently reviewed canonical input.
"""
import hashlib
import json
from .financial_core_rules_m14 import profit_pool
from .business_rules_m09 import integer

BUCKETS=('settled_revenue_kobo','refunds_kobo','commissions_kobo',
         'attributable_cost_kobo','allocated_shared_cost_kobo','taxes_kobo')
MAX=10**15


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def compile_close(sources, reserves, allocations, roster):
    """Conserve each canonical financial component and each university pool.

    sources are exact signed components, not P&L or bank aggregates; one
    canonical component may be explicitly split across universities. The
    upstream accepted methodology MUST resolve overlapping economic components.
    roster maps appointment ID to the university ID established by evidence.
    """
    if not isinstance(sources,list) or len(sources)>5000 or not isinstance(reserves,list) or len(reserves)>2000 or not isinstance(allocations,list) or len(allocations)>5000 or not isinstance(roster,dict):
        raise ValueError('Bounded reviewed close inputs required')
    totals={};seen=set();parts=0
    for row in sources:
        if not isinstance(row,dict) or set(row)!={'source','bucket','amount_kobo','parts'}:raise ValueError('Invalid canonical component')
        key=row['source'];bucket=row['bucket'];amount=row['amount_kobo']
        if not isinstance(key,str) or not 1<=len(key)<=180 or key in seen or bucket not in BUCKETS:raise ValueError('Duplicate or invalid canonical component')
        integer(amount,-MAX,MAX)
        if not amount:raise ValueError("Zero canonical component")
        seen.add(key)
        if not isinstance(row['parts'],list) or not row['parts']:raise ValueError('Explicit university attribution required')
        used=set();total=0
        for part in row['parts']:
            if not isinstance(part,dict) or set(part)!={'university_id','amount_kobo'}:raise ValueError('Invalid component allocation')
            u=part['university_id'];n=part['amount_kobo'];integer(u,1,2**63-1);integer(n,-MAX,MAX)
            if not n or (n>0)!=(amount>0):raise ValueError("Component sign mismatch")
            if u in used:raise ValueError('Duplicate university component')
            used.add(u);total+=n;parts+=1
            if parts>20000:raise ValueError('Component allocations exceed bound')
            b=totals.setdefault(u,{k:0 for k in BUCKETS});b[bucket]+=n;integer(b[bucket],-MAX,MAX)
        if total!=amount:raise ValueError('Component allocation must conserve amount')
    rmap={}
    for row in reserves:
        if not isinstance(row,dict) or set(row)!={'university_id','approved_reserve_kobo'}:raise ValueError('Explicit approved reserve required')
        u=row['university_id'];integer(u,1,2**63-1);integer(row['approved_reserve_kobo'],0,MAX)
        if u in rmap or u not in totals:raise ValueError('Duplicate or unknown reserve university')
        rmap[u]=row['approved_reserve_kobo']
    if set(rmap)!=set(totals):raise ValueError('Every university needs explicit reserve treatment')
    plans={}
    for u,b in totals.items():
        net=b['settled_revenue_kobo']-sum(b[k] for k in BUCKETS[1:])
        calc={'eligible_net_profit_kobo':net,**profit_pool(net,rmap[u],2500)}
        plans[u]={'university_id':u,**b,'approved_reserve_kobo':rmap[u],**calc,'allocations':[]}
    counted={u:0 for u in plans};used=set()
    for row in allocations:
        if not isinstance(row,dict) or set(row)!={'university_id','appointment_id','amount_kobo'}:raise ValueError('Explicit beneficiary allocation required')
        u=row['university_id'];a=row['appointment_id'];n=row['amount_kobo'];integer(u,1,2**63-1);integer(a,1,2**63-1);integer(n,1,MAX)
        if u not in plans or roster.get(a)!=u or a in used:raise ValueError('Unknown, duplicate or cross-university beneficiary')
        used.add(a);counted[u]+=n;plans[u]['allocations'].append({'appointment_id':a,'amount_kobo':n})
    for u,p in plans.items():
        if counted[u]!=p['pool_kobo']:raise ValueError('Beneficiary total does not match eligible university pool')
        p['allocations'].sort(key=lambda a:a['appointment_id'])
    return [plans[u] for u in sorted(plans)]


def correction_delta(previous,current):
    """Exact per-appointment changes for a reviewed correction; no cross-campus offsets."""
    def amounts(rows):
        out={}
        for p in rows:
            for a in p['allocations']:
                k=(p['university_id'],a['appointment_id'])
                if k in out:raise ValueError('Repeated beneficiary')
                integer(a['amount_kobo'],1,MAX);out[k]=a['amount_kobo']
        return out
    old,new=amounts(previous),amounts(current)
    return [{'university_id':u,'appointment_id':a,'delta_kobo':new.get((u,a),0)-old.get((u,a),0)}
            for u,a in sorted(set(old)|set(new)) if new.get((u,a),0)!=old.get((u,a),0)]
