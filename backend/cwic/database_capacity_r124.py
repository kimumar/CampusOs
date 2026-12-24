"""Read a fresh database-host capacity witness. Unknown remote capacity is not local free space."""
import os
import time
from pathlib import Path

MAX_AGE=90

def database_free_bytes(path,host,name,now=None):
    if not path or not host or not name:raise ValueError('PostgreSQL volume capacity not configured; optional work deferred')
    try:
        with Path(path).open(encoding='ascii') as f:raw=f.read(4097)
    except (OSError,UnicodeError) as exc:raise ValueError('Database capacity witness unavailable; optional work deferred') from exc
    if len(raw)>4096:raise ValueError('Database capacity witness oversized')
    lines=raw.splitlines()
    if len(lines)!=5 or lines[0]!='CW_DB_CAPACITY_V1' or lines[1]!=str(host) or lines[2]!=str(name):raise ValueError('Database capacity witness identity mismatch')
    if not lines[3].isascii() or not lines[3].isdigit() or not lines[4].isascii() or not lines[4].isdigit() or max(len(lines[3]),len(lines[4]))>20:raise ValueError('Invalid database capacity witness')
    stamp,free=map(int,lines[3:]);now=time.time() if now is None else now
    if not 0<=now-stamp<=MAX_AGE:raise ValueError('Stale database capacity witness; optional work deferred')
    return free
