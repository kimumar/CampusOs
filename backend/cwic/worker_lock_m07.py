"""Crash-released host lock for SQLite Autopilot cycles; never delete the lock file."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from functools import wraps
import errno
import os

GUARD=ContextVar('cw_autopilot_pg_guard_m07',default=None)
CYCLE_ACTIVE=ContextVar('cw_autopilot_cycle_active_r98',default=False)
CYCLE_GENERATION=ContextVar('cw_autopilot_generation_r110',default=None)
CYCLE_HOST_EPOCH=ContextVar('cw_autopilot_host_epoch_r110',default=None)


def check_cycle_lock(*,write=False):
    generation=CYCLE_GENERATION.get()
    if generation is not None:
        from campus_gigs.legacy_fence_r98 import assert_generation
        from .worker_write_fence_r110 import check_host_epoch
        check_host_epoch(CYCLE_HOST_EPOCH.get(),write=write)
        assert_generation('autopilot',generation,write=write)
    active=GUARD.get()
    if active is None:return
    guard,pid=active
    from accounts.worker_run056y import WorkerStop
    try:
        with guard.cursor() as cursor:
            # A reconnected connection is not the original advisory-lock session.
            cursor.execute("SELECT pg_backend_pid(), EXISTS (SELECT 1 FROM pg_locks WHERE locktype='advisory' AND pid=pg_backend_pid() AND classid=0 AND objid=56012007 AND objsubid=1 AND granted)")
            actual,held=cursor.fetchone()
        if actual!=pid or not held:raise WorkerStop('Autopilot advisory guard lost')
    except WorkerStop:raise
    except Exception as exc:raise WorkerStop('Autopilot advisory guard unavailable') from exc


@contextmanager
def file_cycle_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        stream.seek(0, 2)
        if stream.tell() == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        locked = False
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
        try:
            yield locked
        finally:
            if locked:
                stream.seek(0)
                if os.name == 'nt':
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


@contextmanager
def cycle_lock():
    if CYCLE_ACTIVE.get():
        check_cycle_lock();yield True;check_cycle_lock();return
    from django.db import connection
    from django.conf import settings
    from campus_gigs.legacy_fence_r98 import new_generation
    from .worker_write_fence_r110 import writer_scope, capture_host_epoch
    epoch=capture_host_epoch()
    if connection.vendor == 'postgresql':
        # Dedicated session; handlers may close their own default connection.
        # Requires direct/session-pooled PostgreSQL, not transaction pooling.
        guard = connection.copy(alias='cw_autopilot_guard_m07')
        try:
            with guard.cursor() as cursor:
                cursor.execute('SELECT pg_backend_pid(), pg_try_advisory_lock(%s)', [56012007])
                pid,locked=cursor.fetchone()
            if not locked:
                yield False;return
            generation=CYCLE_GENERATION.set(new_generation('autopilot'))
            host_token=CYCLE_HOST_EPOCH.set(epoch)
            token=GUARD.set((guard,pid))
            active=CYCLE_ACTIVE.set(bool(locked))
            try:
                with writer_scope(lambda:check_cycle_lock(write=True)):
                    check_cycle_lock();yield True;check_cycle_lock()
            finally:
                CYCLE_HOST_EPOCH.reset(host_token)
                CYCLE_GENERATION.reset(generation)
                CYCLE_ACTIVE.reset(active)
                GUARD.reset(token)
                # Closing the dedicated session releases its lock, including on exceptions.
        finally:
            guard.close()
        return
    if connection.vendor != 'sqlite':
        raise RuntimeError('Unsupported Autopilot lock backend')
    name = str(connection.settings_dict['NAME'])
    if name == ':memory:' or name.startswith('file:memory'):
        path = Path(os.environ.get('CW_STATE_DIR', str(settings.BASE_DIR))) / '.cw_autopilot_test_m07.lock'
    elif name.startswith('file:'):
        raise RuntimeError('SQLite URI requires an explicit supported lock identity')
    else:
        path = Path(str(Path(name).resolve()) + '.cw_autopilot_m07.lock')
    with file_cycle_lock(path) as locked:
        if not locked:
            yield False;return
        generation=CYCLE_GENERATION.set(new_generation('autopilot'))
        host_token=CYCLE_HOST_EPOCH.set(epoch)
        active=CYCLE_ACTIVE.set(True)
        try:
            with writer_scope(lambda:check_cycle_lock(write=True)):
                check_cycle_lock();yield True;check_cycle_lock()
        finally:
            CYCLE_HOST_EPOCH.reset(host_token);CYCLE_GENERATION.reset(generation);CYCLE_ACTIVE.reset(active)


def guarded_cycle_command(func):
    @wraps(func)
    def invoke(self,*args,**kwargs):
        from django.core.management.base import CommandError
        from accounts.worker_run056y import checkpoint
        checkpoint()
        with cycle_lock() as held:
            if not held:raise CommandError('Autopilot writer busy; retry later')
            result=func(self,*args,**kwargs)
            checkpoint();return result
    return invoke
