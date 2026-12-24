"""Retry only short, rolled-back local SQLite writes, never network operations."""
from django.db import connection, transaction, OperationalError
from .qualification_rules056z import retry_busy, sqlite_busy


def write(operation):
    def attempt():
        from .legacy_fence_r98 import fenced_atomic
        with fenced_atomic():
            return operation()
    return retry_busy(attempt, lambda exc: connection.vendor == 'sqlite' and
                      not connection.in_atomic_block and isinstance(exc, OperationalError) and sqlite_busy(exc))
