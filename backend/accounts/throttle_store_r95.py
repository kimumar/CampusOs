"""Database-authoritative fixed-window authentication admission; fail closed.

Use the same DB for every web process. A rejected request does not increment
or extend a victim's window. Expired counters contain no raw email/token/IP.
"""
from django.conf import settings
from django.db import DatabaseError, transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import APIException
from .throttle_rules_r95 import bucket, rolling_key, rolling
from datetime import datetime, timezone as utc_timezone


class ThrottleUnavailable(APIException):
    status_code = 503
    default_detail = 'Authentication temporarily unavailable. Please retry.'
    default_code = 'authentication_throttle_unavailable'


def reserve(lane, now, duration, limit):
    from .models import AuthThrottleBucketR95
    key, expiry, remaining = bucket(settings.SECRET_KEY, lane, now, duration)
    if type(limit) is not int or limit < 1:
        return False, key, remaining
    try:
        with transaction.atomic():
            row, _ = AuthThrottleBucketR95.objects.get_or_create(key=key, defaults={'expires_at':expiry})
            accepted = AuthThrottleBucketR95.objects.filter(pk=row.pk, expires_at=expiry, count__lt=limit).update(count=F('count')+1) == 1
        return accepted, key, remaining
    except DatabaseError as exc:
        raise ThrottleUnavailable() from exc


def reserve_sliding(lane, now, duration, limit):
    """Preserve strict rolling limits for IP/credential/session lanes.

    One DB row per lane, with at most the configured number of timestamps.
    PostgreSQL locks rows; SQLite contention fails closed rather than bypassing.
    """
    from .models import AuthThrottleBucketR95
    key = rolling_key(settings.SECRET_KEY, lane, duration)
    try:
        with transaction.atomic():
            row, _ = AuthThrottleBucketR95.objects.select_for_update().get_or_create(key=key, defaults={'expires_at':datetime.fromtimestamp(now+duration,utc_timezone.utc)})
            try: allowed, history, remaining = rolling(row.events, now, duration, limit)
            except ValueError as exc: raise ThrottleUnavailable() from exc
            if allowed:
                row.events=history
                row.expires_at=datetime.fromtimestamp(history[-1]+duration,utc_timezone.utc)
                row.save(update_fields=['events','expires_at'])
        return allowed, key, remaining
    except DatabaseError as exc:
        raise ThrottleUnavailable() from exc


def release(key):
    from .models import AuthThrottleBucketR95
    # Never decrement a new window or make a count negative. A failed release
    # retains a conservative reservation; correct credentials do not grant extra quota.
    try:
        with transaction.atomic():
            AuthThrottleBucketR95.objects.filter(key=key, count__gt=0, expires_at__gt=timezone.now()).update(count=F('count')-1)
    except DatabaseError:
        pass


def prune(limit=1000):
    from .models import AuthThrottleBucketR95
    now = timezone.now()
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('Invalid cleanup batch')
    ids = list(AuthThrottleBucketR95.objects.filter(expires_at__lte=now).order_by('expires_at','pk').values_list('pk',flat=True)[:limit])
    return AuthThrottleBucketR95.objects.filter(pk__in=ids, expires_at__lte=now).delete()[0]
