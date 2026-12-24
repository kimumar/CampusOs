"""Windows exclusive database-handle primitive for the future guarded cutover.
No live CLI. Caller must keep the scoped server/worker maintenance guard held.
In-place database replacement is deliberately journaled by the source transaction;
a process crash with partial bytes requires manual recovery, never blind overwrite.
"""
from contextlib import contextmanager
import hashlib, os, shutil, tempfile, time
from pathlib import Path
from verify_target05612 import _unsafe
from rehearse_m01_migration import snapshot

CHUNK=1024*1024


def retry_windows_create(create, get_last_error, *, timeout_seconds=45.0,
                         retry_interval_seconds=0.5, clock=time.monotonic, sleep=time.sleep):
    """Bounded retry for transient WinError 32/33 after the managed server exits.

    Other errors fail immediately. Timeout preserves the maintenance guard and
    explicitly forbids deleting lock files or SQLite sidecars.
    """
    if (type(timeout_seconds) not in (int,float) or timeout_seconds<0
            or type(retry_interval_seconds) not in (int,float) or retry_interval_seconds<=0):
        raise ValueError('Invalid exclusive-handle retry window')
    deadline=clock()+timeout_seconds
    while True:
        handle=create()
        if handle is not None:
            return handle
        error=get_last_error()
        if error not in (32,33):
            raise OSError(error,'Unable to acquire exclusive Campus Walk SQLite handle')
        remaining=deadline-clock()
        if remaining<=0:
            raise TimeoutError('SQLite remains open after bounded Windows sharing-violation retries; keep maintenance guard, inspect the exact managed process tree, and do not delete locks or sidecars')
        sleep(min(retry_interval_seconds,remaining))

class LockedSQLite:
    """Operate only through an already exclusive handle, never reopen live DB."""
    def __init__(self,path,stream):
        self.path=Path(path).resolve();self.stream=stream;self.held=True

    def check(self):
        if not self.held or self.stream.closed or not self.path.is_file() or _unsafe(self.path.lstat()):
            raise RuntimeError('Exclusive database handle lost')
        if any(Path(str(self.path)+s).exists() for s in ('-wal','-shm','-journal')):
            raise RuntimeError('Unexpected SQLite sidecar; retain maintenance guard')
        if not os.path.samestat(os.fstat(self.stream.fileno()),self.path.stat()):
            raise RuntimeError('Database identity changed')
        return True

    def digest(self):
        self.check();self.stream.seek(0);h=hashlib.sha256()
        for chunk in iter(lambda:self.stream.read(CHUNK),b''):h.update(chunk)
        self.check();return h.hexdigest()

    def copy_to(self,dest):
        self.check();dest=Path(dest);self.stream.seek(0)
        with dest.open('xb') as out:
            shutil.copyfileobj(self.stream,out,CHUNK);out.flush();os.fsync(out.fileno())
        self.check()

    def snapshot(self, *, approved_m09_price=False):
        self.check()
        with tempfile.TemporaryDirectory(prefix='cw-m08-locked-') as temp:
            copy=Path(temp)/'snapshot.sqlite3';self.copy_to(copy)
            return snapshot(copy,approved_m09_price=approved_m09_price)

    def replace_from(self,source,expected_before):
        """Under continuous handle exclusion, verify a complete replacement or restore.
        Must have a durable external original backup before calling. No atomic rename:
        Windows no-share handle prevents replacing the live file by path.
        """
        self.check()
        if self.digest()!=expected_before:raise RuntimeError('Locked database changed')
        source=Path(source)
        if not source.is_file() or _unsafe(source.lstat()) or source.resolve()==self.path:raise ValueError('Invalid replacement')
        snapshot(source) # validates SQLite integrity, including FKs, on separate file
        with tempfile.TemporaryDirectory(prefix='cw-m08-replace-') as temp:
            original=Path(temp)/'original.sqlite3';self.copy_to(original)
            if self.digest()!=expected_before:raise RuntimeError('Database changed during backup')
            def write(src):
                self.check();self.stream.seek(0)
                with src.open('rb') as f:shutil.copyfileobj(f,self.stream,CHUNK)
                self.stream.truncate();self.stream.flush();os.fsync(self.stream.fileno());self.check()
            try:
                h=hashlib.sha256()
                with source.open('rb') as f:
                    for chunk in iter(lambda:f.read(CHUNK),b''):h.update(chunk)
                expected=h.hexdigest()
                write(source)
                if self.digest()!=expected:raise RuntimeError('Replacement hash mismatch')
            except BaseException:
                write(original)
                if self.digest()!=expected_before:raise RuntimeError('Locked rollback failed; retain guard')
                raise

@contextmanager
def windows_exclusive_database(path, *, timeout_seconds=45.0, retry_interval_seconds=0.5):
    """No-share read/write handle denies all other opens on the existing file.
    No deletion, process killing or sidecar cleanup. Windows integration untested.
    """
    if os.name!='nt':raise RuntimeError('Windows exclusive handle required')
    import ctypes,msvcrt
    from ctypes import wintypes
    path=Path(path).absolute()
    if not path.is_file() or _unsafe(path.lstat()):raise ValueError('Expected regular database file')
    if any(Path(str(path)+s).exists() for s in ('-wal','-shm','-journal')):raise RuntimeError('Database sidecar remains')
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateFileW;create.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,wintypes.LPVOID,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE];create.restype=wintypes.HANDLE
    close=kernel.CloseHandle;close.argtypes=[wintypes.HANDLE];close.restype=wintypes.BOOL
    invalid=ctypes.c_void_p(-1).value
    handle=retry_windows_create(
        lambda: (lambda h: None if h==invalid else h)(create(str(path),0xC0000000,0,None,3,0x00200000,None)),
        ctypes.get_last_error,timeout_seconds=timeout_seconds,
        retry_interval_seconds=retry_interval_seconds)
    try:fd=msvcrt.open_osfhandle(handle,os.O_RDWR|os.O_BINARY)
    except BaseException:close(handle);raise
    with os.fdopen(fd,'r+b',buffering=0) as stream:
        locked=LockedSQLite(path,stream)
        try:locked.check();yield locked
        finally:locked.held=False
