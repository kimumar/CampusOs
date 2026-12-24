"""Durable recruitment generation + dedicated advisory/OS guard.
All new recruitment writers share the original PostgreSQL lock identity and the
legacy SQLite lock path. Never hold a DB write transaction during retrieval.
"""
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from django.conf import settings
from django.db import connection,transaction
from django.db.models import F
from .models import LegacyWorkerFenceR98
from cwic.worker_lock_m07 import file_cycle_lock

ACTIVE=ContextVar('cw_gigs_fence_r98',default=None)
LOCK_ID=35035001


def _stop(message):
    from accounts.worker_run056y import WorkerStop
    raise WorkerStop(message)


def new_generation(scope='gigs'):
    with transaction.atomic():
        LegacyWorkerFenceR98.objects.get_or_create(pk=scope)
        if LegacyWorkerFenceR98.objects.filter(pk=scope).update(generation=F('generation')+1)!=1:_stop('Recruitment fence unavailable')
        return LegacyWorkerFenceR98.objects.values_list('generation',flat=True).get(pk=scope)


def assert_generation(scope,generation,*,write=False):
    current=LegacyWorkerFenceR98.objects.filter(pk=scope,generation=generation)
    if write:
        if not connection.in_atomic_block:raise RuntimeError('Fenced write requires transaction')
        if connection.vendor=='postgresql':
            if current.select_for_update().only('generation').first() is None:_stop('Worker write fence lost')
        elif current.update(generation=F('generation'))!=1:_stop('Worker write fence lost')
    elif not current.exists():_stop('Worker generation lost')


def check_worker_guard(*,write=False):
    active=ACTIVE.get()
    if active is None:return
    generation,guard,pid,epoch=active
    from cwic.worker_write_fence_r110 import check_host_epoch
    check_host_epoch(epoch,write=write)
    if guard is not None:
        try:
            with guard.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid(), EXISTS (SELECT 1 FROM pg_locks WHERE locktype='advisory' AND pid=pg_backend_pid() AND classid=0 AND objid=%s AND objsubid=1 AND granted)",[LOCK_ID])
                actual,held=cursor.fetchone()
        except Exception:_stop('Recruitment advisory guard unavailable')
        if actual!=pid or not held:_stop('Recruitment advisory guard lost')
    assert_generation('gigs',generation,write=write)

@contextmanager
def worker_lock():
    from cwic.worker_write_fence_r110 import writer_scope, capture_host_epoch
    from accounts.worker_run056y import checkpoint
    checkpoint()
    if ACTIVE.get() is not None:
        check_worker_guard();yield True;check_worker_guard();return
    epoch=capture_host_epoch()
    if connection.vendor=='postgresql':
        guard=connection.copy(alias='cw_gigs_guard_r98')
        try:
            with guard.cursor() as cursor:
                cursor.execute('SELECT pg_backend_pid(), pg_try_advisory_lock(%s)',[LOCK_ID]);pid,held=cursor.fetchone()
            if not held:yield False;return
            token=ACTIVE.set((new_generation(),guard,pid,epoch))
            try:
                with writer_scope(lambda:check_worker_guard(write=True)):
                    check_worker_guard();yield True;check_worker_guard()
            finally:ACTIVE.reset(token)
        finally:guard.close()
        return
    if connection.vendor!='sqlite':_stop('Unsupported recruitment lock backend')
    name=str(connection.settings_dict['NAME'])
    legacy=Path(settings.BASE_DIR)/'.gigs035.worker.lock'
    if name.startswith('file:') and 'memory' not in name:_stop('SQLite URI requires explicit lock identity')
    path=legacy if name==':memory:' or name.startswith('file:') else Path(str(Path(name).resolve())+'.cw_gigs_r98.lock')
    with ExitStack() as stack:
        if not stack.enter_context(file_cycle_lock(legacy)):yield False;return
        if path!=legacy and not stack.enter_context(file_cycle_lock(path)):yield False;return
        token=ACTIVE.set((new_generation(),None,None,epoch))
        try:
            with writer_scope(lambda:check_worker_guard(write=True)):
                check_worker_guard();yield True;check_worker_guard()
        finally:ACTIVE.reset(token)

@contextmanager
def fenced_atomic():
    from accounts.worker_run056y import checkpoint
    checkpoint()
    if ACTIVE.get() is None:
        with worker_lock() as held:
            if not held:_stop('Recruitment writer busy; retry later')
            with fenced_atomic():yield
        return
    with transaction.atomic():
        check_worker_guard(write=True)
        yield
        checkpoint()
        check_worker_guard(write=True)


def guarded_command(func):
    @wraps(func)
    def invoke(self,*args,**kwargs):
        from django.core.management.base import CommandError
        from accounts.worker_run056y import checkpoint
        checkpoint()
        with worker_lock() as held:
            if not held:raise CommandError('Recruitment writer busy; retry later')
            result=func(self,*args,**kwargs)
            checkpoint();return result
    return invoke
