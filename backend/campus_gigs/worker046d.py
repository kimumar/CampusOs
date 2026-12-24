"""Isolated ATS preparation processes. Parent is the only Django publisher."""
import multiprocessing as mp
from multiprocessing.connection import wait
from pathlib import Path
import time

class WorkerFailure(RuntimeError):
    pass


def readonly_database():
    """Return the actual selected file, not an inferred default. Never spawn on tests."""
    import os
    from django.db import connection
    if os.environ.get('CW_TEST_DB'):
        return None
    if connection.vendor == 'postgresql':
        return 'postgresql:configured'
    if connection.vendor != 'sqlite':
        return None
    name = str(connection.settings_dict['NAME'])
    if name.startswith('file:') or name == ':memory:':
        return None
    path = Path(name).resolve()
    return str(path) if path.is_file() else None


def prepare_source(task):
    """Child process: read-only database, approved public ATS fetches, no publication."""
    from django.conf import settings
    if settings.configured and 'django.apps' in __import__('sys').modules:
        from django.apps import apps
        if apps.ready:
            raise WorkerFailure('Worker must initialize its own Django registry')
    if task['database']=='postgresql:configured':
        cfg=settings.DATABASES['default'].copy()
        if cfg['ENGINE']!='django.db.backends.postgresql':raise WorkerFailure('Unexpected backend')
        options=cfg.get('OPTIONS',{}).copy()
        options['options']=options.get('options','')+' -c default_transaction_read_only=on'
        cfg.update(OPTIONS=options,CONN_MAX_AGE=0)
        settings.DATABASES['default']=cfg
    else:
        path = Path(task['database']).resolve(strict=True)
        settings.DATABASES['default'] = {'ENGINE':'django.db.backends.sqlite3',
            'NAME':path.as_uri()+'?mode=ro','OPTIONS':{'uri':True,'timeout':10},'CONN_MAX_AGE':0}
    if set(settings.DATABASES) != {'default'}:
        raise WorkerFailure('Unexpected database aliases')
    import django
    django.setup()
    from django.db import connection, connections
    try:
        with connection.cursor() as cursor:
            if connection.vendor=='postgresql':
                cursor.execute('SHOW transaction_read_only')
                enforced=cursor.fetchone()[0]=='on'
            else:
                cursor.execute('PRAGMA query_only=ON')
                cursor.execute('PRAGMA query_only')
                enforced=cursor.fetchone()[0]==1
            if not enforced:
                raise WorkerFailure('Read-only enforcement failed')
        from .models import JobSource
        from .parallel046 import PARALLEL_PROVIDERS
        from .engine036 import refresh
        source=JobSource.objects.get(pk=task['source_id'])
        if source.access_method not in PARALLEL_PROVIDERS:
            raise WorkerFailure('Unsupported parallel provider')
        return refresh(source, request_budget=task['budget'],allow_potential=task['allow_potential'],prepare_only=True,recovery_ids=task.get('recovery_ids'),recovery_records=task.get('recovery_records'),recovery_checkpoint=task.get('recovery_checkpoint'))
    finally:
        connections.close_all()


def _entry(sender, function, task):
    try:
        sender.send((True,function(task)))
    except Exception as exc:
        # Preserve explicit access-denial text only; avoid dumping URLs or secrets.
        from re import fullmatch
        msg=str(exc)
        safe=msg if fullmatch(r'HTTP (401|403|451)|robots policy prohibits retrieval|robots.txt prohibits this source|Non-public destination|Unapproved HTTPS URL',msg) else type(exc).__name__
        try: sender.send((False,safe))
        except (OSError,EOFError): pass
    finally:
        sender.close()


def process_results(tasks, function=prepare_source, seconds=600, stop=lambda:False):
    """Yield results as they arrive. At most four independent processes, bounded lifetime.
    No untrusted serialization is accepted from a network. IPC is private to spawned children.
    Caller must consume or close the iterator. Children cannot publish even if parent dies.
    """
    if not 1<=len(tasks)<=4: raise ValueError('Expected one to four tasks')
    ctx=mp.get_context('spawn'); running={};deadline=time.monotonic()+max(0,seconds)
    try:
        for key,task in tasks:
            receiver,sender=ctx.Pipe(duplex=False)
            proc=ctx.Process(target=_entry,args=(sender,function,task),daemon=True)
            try:proc.start()
            except Exception as exc:
                receiver.close();sender.close();yield key,None,WorkerFailure(type(exc).__name__);continue
            sender.close();running[receiver]=(key,proc)
        while running:
            if stop() or time.monotonic()>=deadline:
                break
            ready=wait(list(running),timeout=min(.5,max(0,deadline-time.monotonic())))
            for receiver in ready:
                key,proc=running.pop(receiver)
                try:
                    ok,value=receiver.recv()
                    result=(key,value,None) if ok else (key,None,WorkerFailure(value))
                except (EOFError,OSError):result=(key,None,WorkerFailure('Worker exited without result'))
                finally:
                    receiver.close();proc.join(timeout=1)
                    if proc.is_alive():proc.terminate();proc.join(timeout=2)
                    if proc.is_alive():proc.kill();proc.join()
                    proc.close()
                yield result
        for receiver,(key,proc) in list(running.items()):
            if proc.is_alive():proc.terminate()
            proc.join(timeout=2)
            if proc.is_alive():proc.kill();proc.join()
            receiver.close();proc.close();running.pop(receiver)
            yield key,None,WorkerFailure('Worker deferred by pause or time budget')
    finally:
        for receiver,(key,proc) in running.items():
            receiver.close()
            if proc.is_alive():proc.terminate()
            proc.join(timeout=2)
            if proc.is_alive():proc.kill();proc.join()
            proc.close()
