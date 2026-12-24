"""Cross-worker cache; optional acceleration, fail through to full live retrieval on DB error.
Fixed slots cap row count, not disk write amplification. No stale-on-error or automatic grants.
"""
from hashlib import sha256
from django.db import DatabaseError,transaction
from django.utils import timezone
from .models import PublicSourceCache056
from .source_cache_rules056 import conditional_headers,validator
from .source_fetch051 import MAX_BYTES

def load(slot,key):
    try:
        with transaction.atomic():row=PublicSourceCache056.objects.filter(slot=slot,key=key).first()
        headers=conditional_headers(row,key,timezone.now())
        return (row,headers) if headers else (None,{})
    except DatabaseError:return None,{}

def store(slot,key,body,etag,last_modified):
    if not 0<len(body)<=MAX_BYTES:return
    try:
        with transaction.atomic():
            digest=sha256(body).hexdigest();now=timezone.now();tag=validator(etag);modified=validator(last_modified)
            row=PublicSourceCache056.objects.select_for_update().filter(slot=slot).first()
            if row is not None and row.key==key and row.digest==digest and bytes(row.body)==body:
                PublicSourceCache056.objects.filter(pk=row.pk,key=key,digest=digest).update(etag=tag,last_modified=modified,checked_at=now)
            else:
                PublicSourceCache056.objects.update_or_create(slot=slot,defaults={'key':key,'body':body,'digest':digest,'etag':tag,'last_modified':modified,'checked_at':now})
    except DatabaseError:pass

def touch(row):
    """A 304 updates only its exact still-current representation, not the cached body."""
    try:
        with transaction.atomic():
            PublicSourceCache056.objects.filter(pk=row.pk,slot=row.slot,key=row.key,digest=row.digest,etag=row.etag,last_modified=row.last_modified,checked_at=row.checked_at).update(checked_at=timezone.now())
    except DatabaseError:pass

def discard(slot,key):
    try:
        with transaction.atomic():PublicSourceCache056.objects.filter(slot=slot,key=key).delete()
    except DatabaseError:pass

def prune():
    from .source_cache_rules056 import MAX_AGE
    now=timezone.now()
    return {'expired_public_cache_rows':PublicSourceCache056.objects.filter(checked_at__lt=now-MAX_AGE).delete()[0]}
