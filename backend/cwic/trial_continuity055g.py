"""Prevent silent loss of historical trial identity coverage when rotating keys.
No deletion/retirement without a reviewed retention policy and explicit migration.
"""
import hashlib
from .trial_rules055e import trial_keys

def fingerprints(env):
    return sorted(hashlib.sha256(b'CampusWalk/trial-key-id/v1\0'+key).hexdigest() for key in trial_keys(env))

def require_overlap(previous,current):
    if not set(previous).issubset(current):raise ValueError('Historical trial key unavailable; restore configured overlap before processing trials')
    return sorted(set(current))

def check_and_record(using='default'):
    import os
    from django.db import transaction
    from .models import TrialKeyContinuity
    current=fingerprints(os.environ)
    with transaction.atomic(using=using):
        row,_=TrialKeyContinuity.objects.using(using).select_for_update().get_or_create(name='trial',defaults={'fingerprints':current})
        from .trust_finish_rules055h import allowed_key_set
        combined=allowed_key_set(row.fingerprints,row.retired_fingerprints,current)
        if combined!=row.fingerprints:
            row.fingerprints=combined;row.save(update_fields=['fingerprints'],using=using)
    return current
