"""Shared local-model admission with bounded Plus waiting and no remote fallback."""
from contextlib import contextmanager
from pathlib import Path
from contextvars import ContextVar
from threading import BoundedSemaphore
from .worker_lock_m07 import file_cycle_lock

LOCK_ID=56012996
_FENCE=ContextVar('cw_model_fence_r136',default=None)
# Each production web worker has four threads. At most one may wait for or
# execute a model workflow; the DB lease remains the cross-process authority.
_MODEL_THREADS=BoundedSemaphore(1)

@contextmanager
def _fenced(check):
    if _FENCE.get() is not None:raise RuntimeError('Nested model admission')
    active=True
    def fence():
        if not active or _FENCE.get() is not fence:raise RuntimeError('Shared model fence inactive')
        check()
    token=_FENCE.set(fence)
    try:
        fence();yield fence;fence()
    finally:
        active=False
        _FENCE.reset(token)

def is_active_fence(fence):
    return callable(fence) and _FENCE.get() is fence



@contextmanager
def _admission(lane, *, queue_check=None):
    from django.db import connection
    from .capacity_m27b import health_check
    def budget_check():
        if queue_check is not None:queue_check()
        health_check(lane)
    budget_check()
    if connection.vendor == 'postgresql':
        guard=connection.copy(alias='cw_model_guard_r96')
        try:
            with guard.cursor() as cursor:
                cursor.execute('SELECT pg_backend_pid(), pg_try_advisory_lock(%s)',[LOCK_ID])
                pid,locked=cursor.fetchone()
            if not locked:raise RuntimeError('Shared model busy')
            def check():
                with guard.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid(), EXISTS (SELECT 1 FROM pg_locks WHERE locktype='advisory' AND pid=pg_backend_pid() AND classid=0 AND objid=%s AND objsubid=1 AND granted)",[LOCK_ID])
                    actual,held=cursor.fetchone()
                if actual!=pid or not held:raise RuntimeError('Shared model lock lost')
            def fence():
                check();budget_check()
            with _fenced(fence) as active_fence:
                yield active_fence
        finally:
            guard.close()
    elif connection.vendor == 'sqlite':
        name=str(connection.settings_dict['NAME'])
        if name==':memory:' or name.startswith('file:'):
            raise RuntimeError('Model requires persistent database lock identity')
        with file_cycle_lock(str(Path(name).resolve())+'.cw_model_r96.lock') as locked:
            if not locked:raise RuntimeError('Shared model busy')
            with _fenced(budget_check) as active_fence:
                yield active_fence
    else:
        raise RuntimeError('Unsupported model lock backend')


@contextmanager
def admission(lane='staging_benchmark', *, authorize=None, account=None, request_id=None):
    from time import monotonic,sleep
    from contextlib import ExitStack
    from .capacity_m27b import ticket,student_ticket,telemetry,permit
    from .adaptive_compute_rules_m35a import InferenceQueueError
    def current_authority():
        if authorize is not None and (not callable(authorize) or authorize() is not True):
            raise PermissionError('Inference authority changed while waiting')
    start=monotonic();admitted=False
    if not _MODEL_THREADS.acquire(blocking=False):
        raise InferenceQueueError('Local inference handler busy.')
    try:
        with ExitStack() as active:
            current_authority()
            student=account is not None
            room=active.enter_context(student_ticket(lane,account,request_id) if student else ticket(lane))
            wait=room.wait if student else room
            deadline=monotonic()+wait
            while True:
                current_authority();permit(lane)
                if not student or room.ready():
                    try:
                        fence=active.enter_context(_admission(lane,queue_check=room.check) if student else _admission(lane));break
                    except RuntimeError as exc:
                        if str(exc)!='Shared model busy':raise
                        if monotonic()>=deadline:
                            if student:raise InferenceQueueError('Inference waiting time expired; retry shortly.') from None
                            raise
                if monotonic()>=deadline:
                    if student:raise InferenceQueueError('Inference waiting time expired; retry shortly.')
                    raise RuntimeError('Shared model busy')
                sleep(min(.15,max(0,deadline-monotonic())))
            if student:room.running()
            current_authority()
            admitted=True;telemetry(lane,'admitted')
            yield fence
            current_authority()
            if student:room.check()
        telemetry(lane,'completed')
    except Exception:
        telemetry(lane,'failed' if admitted else 'denied');raise
    finally:
        try:telemetry(lane,'elapsed_ms',min(180000,int((monotonic()-start)*1000)))
        finally:_MODEL_THREADS.release()
