"""Independent database-coordinated host supervision and monotonic fencing.

This agent records host/process heartbeats and stale-worker observations. It never
kills a process, clears another worker's lease, restarts an ambiguous worker,
changes a payment, or moves money. A worker may only complete with its current
OperationRun fencing token and (when enabled) the current host-agent token.
"""
import os
import platform
import secrets
import uuid
from datetime import timedelta
from django.conf import settings
from django.db import IntegrityError, transaction, connection
from django.db.models import F
from django.utils import timezone
from .host_supervision_rules_m17 import normalize_host_identity, lease_scope, may_renew, may_takeover, observation_key

DEFAULT_LEASE_SECONDS = 90
DEFAULT_STALE_SECONDS = 150


def host_identity():
    configured = os.environ.get('CW_M17_HOST_ID', '').strip()
    raw = configured or platform.node() or 'campuswalk-unknown-host'
    return normalize_host_identity(raw)


def host_fencing_required():
    return bool(getattr(settings, 'CW_M17_HOST_FENCING_REQUIRED', False))


def _acquire(scope, host_id, instance_id, process_id, now, lease_seconds):
    from .models import HostSupervisorLeaseM17
    if not isinstance(scope, str) or not 1 <= len(scope) <= 96:
        raise ValueError('Invalid supervisor lease scope')
    if not isinstance(instance_id, str) or not 16 <= len(instance_id) <= 64:
        raise ValueError('Invalid process instance identity')
    if type(process_id) is not int or process_id < 1:
        raise ValueError('Invalid process identity')
    if type(lease_seconds) is not int or not 30 <= lease_seconds <= 600:
        raise ValueError('Lease duration must be 30..600 seconds')
    try:
        with transaction.atomic():
            HostSupervisorLeaseM17.objects.get_or_create(
                scope=scope,
                defaults={'host_id': host_id, 'process_id': process_id, 'instance_id': instance_id,
                          'lease_id': secrets.token_hex(24), 'fencing_token': 1,
                          'heartbeat_at': now, 'lease_until': now + timedelta(seconds=lease_seconds),
                          'state': 'active', 'metadata': {'agent': 'm17'}},
            )
    except IntegrityError:
        pass
    row = HostSupervisorLeaseM17.objects.select_for_update().get(scope=scope)
    if may_renew(current_host=row.host_id, current_instance=row.instance_id,
                 lease_until=row.lease_until, now=now, host_id=host_id, instance_id=instance_id):
        updated = HostSupervisorLeaseM17.objects.filter(
            pk=row.pk, host_id=host_id, instance_id=instance_id,
            lease_id=row.lease_id, fencing_token=row.fencing_token,
            state='active', lease_until__gt=now,
        ).update(heartbeat_at=now, lease_until=now + timedelta(seconds=lease_seconds),
                 process_id=process_id)
        if updated != 1:
            return None
        row.refresh_from_db()
        return row
    if not may_takeover(lease_until=row.lease_until, now=now, state=row.state):
        return None
    prior_token = row.fencing_token
    new_lease = secrets.token_hex(24)
    # Conditional update is the final concurrency guard on SQLite and PostgreSQL.
    # select_for_update serializes PostgreSQL writers; the predicate prevents stale writes.
    updated = HostSupervisorLeaseM17.objects.filter(pk=row.pk, fencing_token=prior_token).update(host_id=host_id, process_id=process_id, instance_id=instance_id,
             lease_id=new_lease, fencing_token=F('fencing_token') + 1,
             heartbeat_at=now, lease_until=now + timedelta(seconds=lease_seconds),
             state='active', metadata={'agent': 'm17'})
    if updated != 1:
        return None
    row.refresh_from_db()
    return row


@transaction.atomic
def acquire_host_lease(host_id=None, instance_id=None, process_id=None, now=None, lease_seconds=DEFAULT_LEASE_SECONDS):
    host_id = host_id or host_identity()
    instance_id = instance_id or uuid.uuid4().hex
    process_id = process_id or os.getpid()
    now = now or timezone.now()
    return _acquire(lease_scope(host_id), host_id, instance_id, process_id, now, lease_seconds)


@transaction.atomic
def acquire_global_supervisor_lease(host_id, instance_id, process_id=None, now=None, lease_seconds=DEFAULT_LEASE_SECONDS):
    return _acquire('global', host_id, instance_id, process_id or os.getpid(), now or timezone.now(), lease_seconds)


def active_host_fence(host_id=None, now=None):
    from .models import HostSupervisorLeaseM17
    host_id = host_id or host_identity()
    now = now or timezone.now()
    row = HostSupervisorLeaseM17.objects.filter(scope=lease_scope(host_id), host_id=host_id,
        state='active', lease_until__gt=now).first()
    return row.fencing_token if row else None


def assert_host_fence(host_id, fencing_token, now=None):
    from .models import HostSupervisorLeaseM17
    now = now or timezone.now()
    if type(fencing_token) is not int or fencing_token < 1 or not HostSupervisorLeaseM17.objects.filter(
        scope=lease_scope(host_id), host_id=host_id, fencing_token=fencing_token,
        state='active', lease_until__gt=now).exists():
        raise RuntimeError('Host supervisor fencing token lost or expired')
    return True


@transaction.atomic
def release_lease(scope, host_id, instance_id, lease_id, fencing_token, now=None):
    from .models import HostSupervisorLeaseM17
    now = now or timezone.now()
    return HostSupervisorLeaseM17.objects.filter(scope=scope, host_id=host_id,
        instance_id=instance_id, lease_id=lease_id, fencing_token=fencing_token,
        state='active', lease_until__gt=now).update(state='released', heartbeat_at=now, lease_until=now) == 1


def supervise_stale_hosts(*, now=None, stale_seconds=DEFAULT_STALE_SECONDS, limit=100):
    """Leader-only bounded observation. Does not clear leases or restart processes."""
    from .models import HostSupervisorLeaseM17, OperationRun
    from .services import record_event
    if type(stale_seconds) is not int or not 60 <= stale_seconds <= 3600:
        raise ValueError('Stale threshold must be 60..3600 seconds')
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError('Observation limit must be 1..200')
    now = now or timezone.now()
    cutoff = now - timedelta(seconds=stale_seconds)
    stale_hosts = list(HostSupervisorLeaseM17.objects.filter(scope__startswith='host:', state='active',
        lease_until__lte=cutoff).order_by('lease_until')[:limit])
    observations = 0
    for host in stale_hosts:
        key = observation_key('host_agent_stale', host.host_id, host.fencing_token, host.heartbeat_at.isoformat())
        record_event(key=key, kind='operations.host_agent_stale_m17', payload={
            'host_id': host.host_id, 'fencing_token': host.fencing_token,
            'last_heartbeat_at': host.heartbeat_at.isoformat(), 'process_id': host.process_id,
            'automatic_restart': False, 'lease_cleared': False,
        })
        expired_workers = list(OperationRun.objects.filter(lease_host=host.host_id,
            lease_until__lte=now).order_by('task').values('task', 'lease_fencing_token', 'lease_until')[:limit])
        for worker in expired_workers:
            worker_key = observation_key('worker_lease_expired', host.host_id,
                max(1, int(worker['lease_fencing_token'] or 1)), f"{worker['task']}:{worker['lease_until']}")
            record_event(key=worker_key, kind='operations.worker_host_lease_expired_m17', payload={
                'host_id': host.host_id, 'task': worker['task'],
                'worker_fencing_token': int(worker['lease_fencing_token'] or 0),
                'automatic_restart': False, 'lease_cleared': False,
            })
            observations += 1
        observations += 1
    return {'stale_host_agents': len(stale_hosts), 'observations_written_or_confirmed': observations,
            'processes_terminated': 0, 'worker_leases_cleared': 0,
            'automatic_restarts': 0, 'financial_side_effects': False,
            'checked_at': now.isoformat()}


def reconcile_inherited_workers(*, now=None, limit=150):
    """Classify inherited registered workers without clearing leases or bypassing normal claims."""
    from .models import OperationRun
    from .autopilot052 import tasks
    from .task_control_m07 import paused
    from .services import record_event
    now = now or timezone.now()
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError('Worker reconciliation limit must be 1..200')
    configured = tasks()
    names = sorted(configured)[:limit]
    rows = {row.task: row for row in OperationRun.objects.filter(task__in=names)}
    counts = {'uninitialized': 0, 'paused': 0, 'leased': 0, 'retry_due': 0, 'backoff': 0, 'due': 0}
    observations = 0
    for name in names:
        row = rows.get(name)
        if row is None:
            state = 'uninitialized'
        elif paused(name):
            state = 'paused'
        elif row.lease_id and row.lease_until and row.lease_until > now:
            state = 'leased'
        elif row.next_due and row.next_due > now:
            state = 'backoff'
        elif row.failures:
            state = 'retry_due'
        else:
            state = 'due'
        counts[state] += 1
        if state in ('retry_due', 'due') and row is not None:
            host = row.lease_host or host_identity()
            token = max(1, int(row.lease_fencing_token or 1))
            key = observation_key('worker_due_for_claim', host, token, f'{name}:{row.next_due}:{state}')
            record_event(key=key, kind='operations.worker_due_for_claim_m17', payload={
                'task': name, 'state': state, 'fencing_token': int(row.lease_fencing_token or 0),
                'normal_autopilot_claim_required': True, 'lease_cleared': False,
                'automatic_restart': False,
            })
            observations += 1
    return {'configured_workers': len(names), 'states': counts,
            'retry_observations_written_or_confirmed': observations,
            'leases_cleared': 0, 'processes_terminated': 0,
            'automatic_restarts': 0, 'financial_side_effects': False}


@transaction.atomic
def heartbeat_once(*, host_id=None, instance_id=None, process_id=None, now=None,
                   lease_seconds=DEFAULT_LEASE_SECONDS, stale_seconds=DEFAULT_STALE_SECONDS):
    host_id = host_id or host_identity()
    if host_fencing_required() and connection.vendor != 'postgresql':
        raise RuntimeError('Multi-host fencing requires PostgreSQL row-lock semantics; worker claims remain blocked.')
    instance_id = instance_id or uuid.uuid4().hex
    process_id = process_id or os.getpid()
    now = now or timezone.now()
    host_lease = acquire_host_lease(host_id, instance_id, process_id, now, lease_seconds)
    if host_lease is None:
        return {'state': 'host_lease_owned_elsewhere', 'host_id': host_id,
                'financial_side_effects': False}
    leader = acquire_global_supervisor_lease(host_id, instance_id, process_id, now, lease_seconds)
    if leader is None:
        return {'state': 'host_heartbeat_recorded', 'host_id': host_id,
                'host_fencing_token': host_lease.fencing_token, 'global_supervisor': False,
                'financial_side_effects': False}
    observed = supervise_stale_hosts(now=now, stale_seconds=stale_seconds)
    worker_recovery = reconcile_inherited_workers(now=now, limit=150)
    return {'state': 'host_supervisor_leader', 'host_id': host_id,
            'host_fencing_token': host_lease.fencing_token,
            'global_fencing_token': leader.fencing_token,
            'global_supervisor': True, 'observations': observed,
            'inherited_worker_recovery': worker_recovery,
            'financial_side_effects': False}
