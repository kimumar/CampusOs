"""Bounded, deterministic career queue fairness without changing eligibility."""
from collections import defaultdict,deque
from time import monotonic

# Public source work only. Paid search counters remain in their original workers.
def fair_sources(lane, source_key, source_rank):
    groups=defaultdict(deque)
    for item in lane: groups[source_key(item)].append(item)
    order=sorted(groups,key=lambda key:(source_rank(key),str(key)))
    while order:
        next_order=[]
        for key in order:
            yield groups[key].popleft()
            if groups[key]:next_order.append(key)
        order=next_order


def bounded_passes(run, *, critical, max_passes=3, seconds=100, progress_key='checked', clock=monotonic, checkpoint=lambda:None):
    """Run existing small fenced batches; stop on no progress or elapsed time.
    A batch itself retains its original network/worker deadline; no parallel writes.
    """
    start=clock(); totals={}; passes=0; partial=False; deferred=False
    for _ in range(max_passes if critical else 1):
        checkpoint()
        if passes and clock()-start>=seconds:break
        result=run();passes+=1
        from cwic.worker_outcomes_r115 import adverse
        partial=partial or adverse(result)
        deferred=deferred or result.get('deferred_budget') is True or result.get('deferred') is True
        for key,value in result.items():
            if type(value) is int:totals[key]=totals.get(key,0)+value
        if not result.get(progress_key,0):break
    return {**totals,'passes_r80':passes,**({'status':'partial'} if partial else {}),**({'deferred_budget':True} if deferred else {})}


def priority_region(index, original):
    # Half the paid Gigs searches deliberately focus on Nigeria-accessible markets.
    # Other slots retain the existing worldwide rotation.
    return ('Nigeria','West Africa remote','worldwide remote','Africa remote')[(index//2)%4] if index%2==0 else original
