"""Shared conservative circuit breaker using the existing expiring DB counter.
Called inside shared model admission; no separate worker, queue or migration.
Reserve before inference, so interrupted calls count until the cooldown expires.
"""
from contextlib import contextmanager
from accounts.throttle_rules_r95 import rolling

LANE='private-model-runtime-circuit:r127'
WINDOW=300
LIMIT=3


def circuit_state(history,now):
    if not isinstance(history,list) or any(type(t) not in (int,float) or t>now for t in history):
        raise ValueError('Invalid model circuit state')
    return rolling(history,now,WINDOW,LIMIT)


@contextmanager
def model_attempt():
    from django.conf import settings
    from django.utils import timezone
    from django.db import transaction
    from accounts.models import AuthThrottleBucketR95
    from accounts.throttle_rules_r95 import rolling_key
    from datetime import datetime,timezone as utc
    now=timezone.now().timestamp()
    key=rolling_key(settings.SECRET_KEY,LANE,WINDOW)
    with transaction.atomic():
        row,_=AuthThrottleBucketR95.objects.select_for_update().get_or_create(key=key,defaults={'expires_at':datetime.fromtimestamp(now+WINDOW,utc)})
        allowed,events,_=circuit_state(row.events,now)
        if not allowed:raise RuntimeError('Local model circuit cooling down')
        row.events=events;row.expires_at=datetime.fromtimestamp(now+WINDOW,utc)
        row.save(update_fields=['events','expires_at'])
    yield
    # Only successful transport/output resets the circuit. A changed row must
    # not erase another admission's failure history after a lost outer fence.
    with transaction.atomic():
        row=AuthThrottleBucketR95.objects.select_for_update().filter(key=key).first()
        if row is not None and row.events==events:
            row.delete()
