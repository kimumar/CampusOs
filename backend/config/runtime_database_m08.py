"""Loopback debug connection identity proof; no credential/path output."""
import os
from pathlib import Path


def matches_sqlite_connection(connection, expected):
    if connection.vendor != 'sqlite':
        return False
    expected=Path(expected)
    if not expected.is_file() or expected.is_symlink():
        return False
    try:
        with connection.cursor() as cursor:
            cursor.execute('PRAGMA database_list')
            main=[row[2] for row in cursor.fetchall() if row[1]=='main']
            if len(main)!=1 or not main[0]:return False
            actual=Path(main[0])
            return actual.is_file() and not actual.is_symlink() and os.path.samefile(actual,expected)
    except (OSError,ValueError):
        return False
