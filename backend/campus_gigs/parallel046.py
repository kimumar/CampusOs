"""Bounded independent-host fetches. Database publication remains single-writer."""
from collections import deque

PARALLEL_PROVIDERS=frozenset({'greenhouse','lever','ashby','smartrecruiters','workable','recruitee','personio'})

def batches(items,host_for,width=4):
    if type(width) is not int or not 1<=width<=4:raise ValueError('Fetch width must be 1..4')
    pending=deque(items)
    while pending:
        first=pending.popleft(); host=host_for(first); group=[first]
        if host:
            used={host}; remaining=deque()
            while pending:
                item=pending.popleft(); key=host_for(item)
                if key and key not in used and len(group)<width:
                    group.append(item);used.add(key)
                else:remaining.append(item)
            pending=remaining
        yield group

def fetch_group(items,fetch,width=4):
    """Return ordered results and actual exceptions, including partial network failures."""
    if type(width) is not int or not 1<=width<=4 or len(items)>4:raise ValueError('Fetch group must contain at most four items')
    if not items:return []
    # DB-backed admission and worker guards are connection/thread-bound.
    # A sequential wave keeps the parent generation and stop checkpoints;
    # never copy a PostgreSQL guard into another thread.
    out=[]
    for item in items:
        try:out.append((fetch(item),None))
        except Exception as exc:
            # Do not turn cooperative stop into a failed source and continue.
            if any(c.__name__=='WorkerStop' for c in type(exc).__mro__):raise
            out.append((None,exc))
    return out
