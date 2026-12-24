"""Pure rules for bounded worker supervision; never infer process death or repair authority."""
import hashlib
import json

ANOMALY_STATES = frozenset({'abandoned lease', 'retry due', 'retry waiting', 'overdue'})


def observation_key(task, state, last_success, next_due, failures, lease_until):
    if not isinstance(task, str) or not task or len(task) > 60:
        raise ValueError('Invalid task identity')
    if state not in ANOMALY_STATES:
        raise ValueError('Only observed anomaly states create a supervision receipt')
    if type(failures) is not int or failures < 0:
        raise ValueError('Invalid failure count')
    payload = {'task': task, 'state': state, 'last_success': last_success,
               'next_due': next_due, 'failures': failures, 'lease_until': lease_until}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return 'm17-worker-observation:' + digest


def summarize(rows, cycle_state):
    if not isinstance(rows, list) or len(rows) > 200:
        raise ValueError('Invalid bounded worker inventory')
    counts = {}
    anomalies = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('task'), str) or not isinstance(row.get('state'), str):
            raise ValueError('Invalid worker observation')
        state = row['state']
        counts[state] = counts.get(state, 0) + 1
        if state in ANOMALY_STATES:
            anomalies.append(row['task'])
    return {
        'workers_observed': len(rows),
        'state_counts': dict(sorted(counts.items())),
        'anomaly_tasks': sorted(set(anomalies)),
        'cycle_state': cycle_state,
        'process_death_confirmed': False,
        'leases_cleared': 0,
        'automatic_restarts': 0,
        'money_moved': False,
    }
