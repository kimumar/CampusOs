"""Transaction-scoped fence for ORM writes made by a worker.

The generation/claim row is locked in the same database transaction as the
mutation, so a replacement epoch cannot overtake a stale writer's commit.
No DB transaction is opened around network retrieval or an entire cycle.
Django's synchronous worker connections are thread-local; child processes must
remain read-only or use their own explicitly admitted writer scope.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from collections import deque

CHECKS = ContextVar('cw_write_fences_r110', default=())
CHECKING = ContextVar('cw_write_fence_check_r110', default=False)


def statement_kind(sql):
    # The application uses ORM DML. Unknown forms are refused rather than
    # accidentally treating a writable CTE or SQL procedure as a read.
    first = str(sql).lstrip().split(None, 1)[0].upper() if str(sql).strip() else ''
    if first in {'INSERT', 'UPDATE', 'DELETE', 'REPLACE', 'WITH'}:
        return 'write'
    if first in {'SELECT', 'SHOW', 'EXPLAIN', 'BEGIN', 'SAVEPOINT', 'RELEASE', 'ROLLBACK', 'SET'}:
        return 'read_or_control'
    return 'unknown'


class BufferedReturningCursor:
    """Drain SQLite RETURNING while the fence transaction is still open.

    Django's CursorWrapper obtains results from its underlying cursor after
    execute() returns. Keep those rows available, without leaving a statement
    active at COMMIT. The wrapper remains transparent for subsequent queries.
    """
    def __init__(self, cursor, rows):
        self.raw=cursor
        self.rows=deque(rows)
    def __getattr__(self, name):
        return getattr(self.raw,name)
    def execute(self,*args,**kwargs):
        self.rows=None
        return self.raw.execute(*args,**kwargs)
    def executemany(self,*args,**kwargs):
        self.rows=None
        return self.raw.executemany(*args,**kwargs)
    def fetchone(self):
        if self.rows is None:return self.raw.fetchone()
        return self.rows.popleft() if self.rows else None
    def fetchmany(self,size=None):
        if self.rows is None:return self.raw.fetchmany() if size is None else self.raw.fetchmany(size)
        size=self.raw.arraysize if size is None else size
        return [self.rows.popleft() for _ in range(min(max(0,size),len(self.rows)))]
    def fetchall(self):
        if self.rows is None:return self.raw.fetchall()
        rows=list(self.rows);self.rows.clear();return rows
    def __iter__(self):return self
    def __next__(self):
        row=self.fetchone()
        if row is None:raise StopIteration
        return row


def drain_returning(context):
    wrapper=context['cursor']
    raw=wrapper.cursor
    if isinstance(raw,BufferedReturningCursor):raw=raw.raw
    if raw.description is not None:
        wrapper.cursor=BufferedReturningCursor(raw,raw.fetchall())


def execute_fenced(execute, sql, params, many, context):
    checks = CHECKS.get()
    if not checks or CHECKING.get():
        return execute(sql, params, many, context)
    kind = statement_kind(sql)
    if kind == 'read_or_control':
        return execute(sql, params, many, context)
    if kind != 'write':
        raise RuntimeError('Unsupported SQL inside worker writer scope')
    from django.db import transaction
    conn = context['connection']
    if conn.alias != 'default':
        raise RuntimeError('Worker writes require the fenced default database')
    def guarded():
        token = CHECKING.set(True)
        try:
            for check in checks:
                check()
        except BaseException:
            # A caller catching a lost-fence exception must not commit earlier work.
            transaction.set_rollback(True, using=conn.alias)
            raise
        finally:
            CHECKING.reset(token)
        return execute(sql, params, many, context)
    if conn.in_atomic_block:
        return guarded()
    if not conn.get_autocommit():
        raise RuntimeError('Unmanaged worker transaction refused')
    with transaction.atomic(using=conn.alias):
        result=guarded()
        # SQLite cannot commit an unfinished INSERT/UPDATE/DELETE RETURNING.
        if getattr(conn, "vendor", None)=="sqlite":
            drain_returning(context)
        return result


@contextmanager
def writer_scope(check):
    from django.db import connections
    prior = CHECKS.get()
    token = CHECKS.set((*prior, check))
    try:
        if prior:
            yield
        else:
            from contextlib import ExitStack
            with ExitStack() as stack:
                for alias in connections:
                    stack.enter_context(connections[alias].execute_wrapper(execute_fenced))
                yield
    finally:
        CHECKS.reset(token)


def capture_host_epoch():
    """Bind legacy workers to the configured host supervisor when required."""
    from django.conf import settings
    if not getattr(settings, 'CW_M17_HOST_FENCING_REQUIRED', False):
        return None
    from django.db import connection
    from accounts.worker_run056y import WorkerStop
    from .host_supervision_m17 import host_identity, active_host_fence
    if connection.vendor != 'postgresql':
        raise WorkerStop('Required multi-host fencing needs PostgreSQL')
    host = host_identity()
    epoch = active_host_fence(host)
    if not epoch:
        raise WorkerStop('Required host supervisor lease missing')
    return host, epoch


def check_host_epoch(epoch, *, write=False):
    if epoch is None:
        from django.conf import settings
        if getattr(settings, 'CW_M17_HOST_FENCING_REQUIRED', False):
            from accounts.worker_run056y import WorkerStop
            raise WorkerStop('Required host epoch missing')
        return
    from django.db import connection
    from django.utils import timezone
    from accounts.worker_run056y import WorkerStop
    from .models import HostSupervisorLeaseM17
    host, fence = epoch
    rows = HostSupervisorLeaseM17.objects.filter(scope='host:'+host, host_id=host,
        fencing_token=fence, state='active')
    if write:
        if not connection.in_atomic_block:
            raise RuntimeError('Host write fence requires transaction')
        rows = rows.select_for_update()
    row = rows.first()
    if row is None or row.lease_until <= timezone.now():
        raise WorkerStop('Host supervisor epoch lost or expired')
