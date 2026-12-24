"""Pure host identity, lease and fencing rules for M17."""
import hashlib
import json
import re

HOST_ID_RE = re.compile(r'^[a-f0-9]{32,64}$')


def normalize_host_identity(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('A non-empty host identity is required')
    digest = hashlib.sha256(value.strip().encode('utf-8')).hexdigest()
    return digest


def lease_scope(host_id):
    if not isinstance(host_id, str) or not HOST_ID_RE.fullmatch(host_id):
        raise ValueError('Invalid host identity digest')
    return 'host:' + host_id


def may_renew(*, current_host, current_instance, lease_until, now, host_id, instance_id):
    """A live lease may only be renewed by the same host process instance."""
    if current_host != host_id or current_instance != instance_id:
        return False
    return lease_until is not None and lease_until > now


def may_takeover(*, lease_until, now, state):
    """Expired/released leases may be claimed; a live lease is never stolen."""
    return state == 'released' or lease_until is None or lease_until <= now


def observation_key(kind, host_id, fencing_token, observed_at):
    if kind not in ('host_agent_stale', 'worker_lease_expired', 'worker_due_for_claim'):
        raise ValueError('Unknown host supervision observation')
    if not isinstance(host_id, str) or not HOST_ID_RE.fullmatch(host_id):
        raise ValueError('Invalid host identity')
    if type(fencing_token) is not int or fencing_token < 1:
        raise ValueError('Invalid fencing token')
    payload = {'kind': kind, 'host_id': host_id, 'fencing_token': fencing_token,
               'observed_at': str(observed_at)}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return 'm17-host-observation:' + digest
