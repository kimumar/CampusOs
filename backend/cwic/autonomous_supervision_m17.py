"""Bounded autonomous worker supervision with durable observations only.
No PID termination, lease theft, automatic repair, payout or provider mutation.
"""
from django.db import transaction
from django.utils import timezone
from .autonomous_ops_rules_m17 import ANOMALY_STATES, observation_key, summarize


@transaction.atomic
def supervise(limit=100, now=None):
    if type(limit) is not int or not 1 <= limit <= 150:
        raise ValueError('Supervisor batch limit must be 1..150')
    now = now or timezone.now()
    from .operations_intelligence056 import task_health
    from .recovery056 import observe_task, cycle_health
    from .services import record_event
    rows = task_health(now)[:limit]
    observed = 0
    for row in rows:
        task = row['task']
        state = row['state']
        if state not in ANOMALY_STATES or task == 'autonomous_worker_supervision_m17':
            continue
        recovery = observe_task(task, True, now)
        key = observation_key(task, state, row.get('last_success'), row.get('next_due'), row.get('failures', 0), row.get('lease_until'))
        record_event(key=key, kind='operations.worker_supervision_observed_m17', payload={
            'task': task, 'state': state,
            'recovery_observation': recovery or 'existing_or_not_created',
            'process_death_confirmed': False, 'automatic_restart': False,
        })
        observed += 1
    cycle = cycle_health(now)
    result = summarize(rows, cycle['state'])
    result.update({
        'observations_written_or_confirmed': observed,
        'open_task_recovery_records': __import__('cwic.models', fromlist=['TaskRecovery056']).TaskRecovery056.objects.filter(verified_at__isnull=True).count(),
        'checked_at': now.isoformat(),
        'financial_side_effects': False,
    })
    return result
