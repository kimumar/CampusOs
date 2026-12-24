"""Short DB transactions serialize queue growth and optional response reservations."""
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from .models import ResourceAdmissionR119
from .resource_admission_rules_r119 import next_reservation


def lock(key):
    if transaction.get_autocommit():raise RuntimeError('Resource gate requires a transaction')
    ResourceAdmissionR119.objects.get_or_create(pk=key)
    # UPDATE acquires a real write lock on SQLite and a row lock on PostgreSQL.
    rows=ResourceAdmissionR119.objects.filter(pk=key)
    if rows.update(window=F('window'))!=1:raise RuntimeError('Resource gate unavailable')
    return rows.get()


def reserve_response(amount):
    # Never permit a network body read to be funded by a rollbackable transaction.
    if not transaction.get_autocommit():raise ValueError('Response reservation requires committed transaction')
    with transaction.atomic(durable=True):
        row=lock('optional-response-bytes')
        hour=int(timezone.now().timestamp())//3600
        row.reserved_bytes=next_reservation(row.window,row.reserved_bytes,hour,amount)
        row.window=hour
        row.save(update_fields=['window','reserved_bytes'])
