from contextlib import contextmanager
from django.db import connection,transaction
@contextmanager
def financial_snapshot():
    if connection.in_atomic_block:
        # Cannot alter isolation once a surrounding transaction has begun.
        yield False
        return
    with transaction.atomic():
        if connection.vendor=='postgresql':
            with connection.cursor() as cursor:cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        yield connection.vendor in {'postgresql','sqlite'}
