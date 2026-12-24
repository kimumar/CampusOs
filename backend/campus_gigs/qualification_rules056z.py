"""Small, dependency-free qualification recovery and sanitized diagnostics helpers."""
import re
import time
import traceback
from pathlib import Path


def failure_count(value):
    if isinstance(value, bool):
        return 0
    try:
        return max(0, min(30, int(value)))
    except (ValueError, TypeError, OverflowError):
        return 0


def sqlite_busy(exc):
    # Narrow retry scope: lock contention only, never schema or integrity errors.
    return str(exc).strip().lower() in {
        'database is locked', 'database table is locked', 'database schema is locked',
    }


def retry_busy(operation, retryable, sleep=time.sleep):
    for delay in (0.25, 0.75, 1.5, None):
        try:
            return operation()
        except Exception as exc:
            if delay is None or not retryable(exc):
                raise
            sleep(delay)


def failure_info(exc):
    # No messages, URLs, local directory paths, query parameters or credentials.
    frames = traceback.extract_tb(exc.__traceback__)
    frame = frames[-1] if frames else None
    kind = type(exc).__name__
    out = {'error': kind if re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]{0,79}',kind) else 'Exception',
           'error_code': 'sqlite_lock' if sqlite_busy(exc) else 'exception'}
    source_id=getattr(exc,'qualification_source_id',None)
    if type(source_id) is int:out['source_id']=source_id
    if frame:
        out.update(error_file=Path(frame.filename).name[:100], error_line=frame.lineno,
                   error_function=frame.name[:80])
    return out
