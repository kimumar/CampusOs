"""Private profile snapshot CAS. Revision is opaque, account-bound and content-bound."""
import hashlib
import hmac
import json

FIELDS = ('preferred_name', 'institution_type', 'institution', 'department', 'level', 'pulse_opt_in')
SYNC_FIELDS = FIELDS[:-1]  # Pulse privacy consent is not a device-sync field.


def revision(secret, user_id, modified, values):
    payload = json.dumps([str(user_id), modified, {k: values[k] for k in FIELDS}],
                         sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def decision(current, desired, token, base):
    # Identical retry is safe even if the response to the original write was lost.
    if all(current[k] == v for k, v in desired.items()):
        return 'unchanged'
    if not isinstance(base, str) or len(base) != 64 or any(c not in "0123456789abcdef" for c in base) or not hmac.compare_digest(token, base):
        return 'conflict'
    return 'write'
