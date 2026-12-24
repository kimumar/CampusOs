"""No extra worker or assessment store. A recent timed attempt blocks answer services.
The guard conservatively lasts until the original deadline even after submission.
"""
from .assessment_rules_r147 import active_deadline


def active(user,now=None,*,protected_only=False):
    from django.utils import timezone
    from django.utils.dateparse import parse_datetime
    from cwic.models import DomainEvent
    from .campaigns_r64 import PREFIX
    from datetime import timedelta
    now=now or timezone.now()
    # Timed policy caps duration at two hours. Indexed kind/time narrows the read.
    # Include a minute for creation-clock skew; future/conflicting timestamps fail closed.
    query=DomainEvent.objects.filter(kind__in=[PREFIX+'timed_attempt',PREFIX+'coding_attempt',PREFIX+'finalist_start_r153'],created_at__gte=now-timedelta(seconds=7260),payload__entrant=str(user.pk))
    if protected_only:query=query.filter(payload__integrity_policy__isnull=False)
    rows=query.order_by('-pk')[:41]
    for i,row in enumerate(rows):
        if i>=40:return True
        try:
            start=parse_datetime(row.payload['started_at']);end=parse_datetime(row.payload['deadline'])
            if start>now or active_deadline(start,end,now):return True
        except (ValueError,TypeError,KeyError,AttributeError):return True
    return False


def require_inactive(user,now=None):
    if active(user,now):raise PermissionError('Practice and academic assistance are unavailable during the timed assessment window.')


def require_protected_inactive(user):
    if active(user,protected_only=True):raise PermissionError('Study assistance is unavailable during protected competition windows.')
