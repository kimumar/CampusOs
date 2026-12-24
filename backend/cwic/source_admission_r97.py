"""Fixed-capacity cross-process public discovery admission, not an auth-network gate.
No dynamic per-URL lock files; one host lane and one of four global lanes.
A busy lane is retryable, never a reason to reuse stale permission or data.
"""
from contextlib import contextmanager, ExitStack
from hashlib import sha256
from pathlib import Path
from .worker_lock_m07 import file_cycle_lock

HOST_BASE=56013000
GLOBAL_BASE=56013100
HOST_SLOTS=64
GLOBAL_SLOTS=4


class SourceBusy(ValueError):
    pass


def host_lane(host):
    if not isinstance(host,str) or not host or len(host)>253:raise ValueError('Invalid host')
    return HOST_BASE+int.from_bytes(sha256(host.lower().rstrip('.').encode()).digest()[:4],'big')%HOST_SLOTS


def global_lanes(host):
    start=host_lane(host)%GLOBAL_SLOTS
    return [GLOBAL_BASE+(start+i)%GLOBAL_SLOTS for i in range(GLOBAL_SLOTS)]


@contextmanager
def file_admission(identity,host):
    with ExitStack() as stack:
        def take(lane):return stack.enter_context(file_cycle_lock(f'{identity}.cw_source_r97.{lane}.lock'))
        if not take(host_lane(host)):raise SourceBusy('Source host busy; retry later')
        if not any(take(lane) for lane in global_lanes(host)):raise SourceBusy('Shared source capacity busy')
        yield lambda:None


@contextmanager
def source_admission(host,*,check_budget=True,resource_lane="career_discovery"):
    from django.db import connection
    from accounts.worker_run056y import checkpoint
    from accounts.optional_cost_r98 import require_optional_budget
    from .resource_limits_r98 import optional_resource_check
    from .resource_admission_r119 import reserve_response
    def admit():
        checkpoint();optional_resource_check(lane=resource_lane)
        if check_budget:require_optional_budget()
    checkpoint();optional_resource_check(lane=resource_lane)
    if connection.vendor=='sqlite':
        name=str(connection.settings_dict['NAME'])
        if name==':memory:' or name.startswith('file:'):raise SourceBusy('Persistent source lock identity required')
        with file_admission(str(Path(name).resolve()),host):
            def check():
                checkpoint();optional_resource_check(lane=resource_lane)
            check.reserve_response=reserve_response
            admit();yield check
            check()
        return
    if connection.vendor!='postgresql':raise SourceBusy('Unsupported source admission backend')
    guard=connection.copy(alias='cw_source_r97')
    lanes=[]
    try:
        with guard.cursor() as cursor:
            def take(lane):
                cursor.execute('SELECT pg_backend_pid(),pg_try_advisory_lock(%s)',[lane]);actual,held=cursor.fetchone()
                if lanes and actual!=pid:raise SourceBusy('Source guard session changed')
                if held:lanes.append(lane)
                return actual,held
            pid,held=take(host_lane(host))
            if not held:raise SourceBusy('Source host busy; retry later')
            if not any(take(lane)[1] for lane in global_lanes(host)):raise SourceBusy('Shared source capacity busy')
        def check():
            checkpoint();optional_resource_check(lane=resource_lane)
            with guard.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid(),COUNT(*) FROM pg_locks WHERE locktype='advisory' AND pid=pg_backend_pid() AND classid=0 AND objid IN (%s,%s) AND objsubid=1 AND granted",lanes)
                actual,count=cursor.fetchone()
            if actual!=pid or count!=len(lanes):raise SourceBusy('Source guard lost')
        check.reserve_response=reserve_response
        check();admit();yield check;check()
    finally:guard.close()
