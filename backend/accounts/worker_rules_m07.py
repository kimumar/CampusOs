"""Pure policy for verified idle Windows scheduler controls and heartbeat evidence."""
from datetime import datetime, timedelta


def allowed_action(action, row, maintenance=False):
    if maintenance or not isinstance(row, dict) or row.get('valid') is not True:
        return False
    if action in ('start', 'pause'):
        return row.get('enabled') is True and row.get('state') == 'Ready'
    if action == 'resume':
        return row.get('enabled') is False and row.get('state') == 'Disabled'
    return False


def checkpoint_health(status, finished, point, now):
    if finished is not None:
        return 'finished', None
    if status != 'running' or not isinstance(point, datetime):
        return 'not measured', None
    if point.tzinfo is None or now.tzinfo is None or point > now:
        return 'not measured', None
    age = int((now - point).total_seconds())
    return ('recent checkpoint' if age <= 180 else 'checkpoint stale or blocked'), age


INFRASTRUCTURE_CAP_KOBO = 500_000
INFRASTRUCTURE_ACCOUNTS = frozenset({'hosting_expense', 'api_expense', 'software_expense'})
