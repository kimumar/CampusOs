"""Pure conservative recovery predicates; no authorization by score or label."""
from datetime import timedelta
from hashlib import sha256
from .operations_rules056 import OBSERVED_KINDS


def heartbeat_state(now, started, finished):
    if started is None or started > now:
        return 'not measured'
    if finished is not None and not started <= finished <= now:
        return 'not measured'
    if finished is not None:
        return 'recent completed cycle' if now-finished <= timedelta(minutes=5) else 'stale completed cycle'
    return 'cycle in progress' if now-started <= timedelta(minutes=30) else 'stalled or unavailable'


def verified_task(now, observed, success, failures, lease):
    return bool(success and observed < success <= now and not failures and not lease)


def replay_supported(consumer, kind, version, status):
    return consumer == 'operations_daily_counts_v1' and kind in OBSERVED_KINDS and type(version) is int and version == 1 and status == 'dead'


def verified_replay(now, approved, completed, status):
    return bool(status == 'done' and completed and approved <= completed <= now)


def corrupt_cache(body, digest, maximum):
    return not 0 < len(body) <= maximum or sha256(body).hexdigest() != digest


def recruitment_cycle_state(now, started, finished, status, result, heartbeat, max_age_hours):
    """Cadence is supervisor-configured; a skipped tick is not discovery evidence."""
    if type(max_age_hours) is not int or not 1<=max_age_hours<=168:
        raise ValueError('Invalid recruitment cadence')
    if started is None or started>now:return 'not measured'
    if finished is None:
        return 'running' if status=='running' and heartbeat=='heartbeat_recent' else 'stalled or unavailable'
    if not started<=finished<=now:return 'not measured'
    if status!='success' or result!='cycle_finished':return 'no completed successful discovery'
    return 'recent successful discovery' if now-finished<=timedelta(hours=max_age_hours) else 'stale successful discovery'
