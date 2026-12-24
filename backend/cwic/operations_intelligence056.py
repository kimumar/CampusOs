"""Read-only operational diagnostics and one transactional aggregate consumer."""
from datetime import timedelta, timezone as utc
from django.db.models import F, Q, Count, Exists, OuterRef, Subquery
from django.utils import timezone
from .models import OperationalEventDay056, OperationRun, DomainEvent, EventDelivery056, GovernanceRequest, Report
from .operations_rules056 import OBSERVED_KINDS, task_state
from .event_delivery056 import drain

CONSUMER = 'operations_daily_counts_v1'

def observe(event):
    # Called only inside event_delivery056.process's transaction.
    row, _ = OperationalEventDay056.objects.get_or_create(day=event.created_at.astimezone(utc.utc).date(), kind=event.kind)
    OperationalEventDay056.objects.filter(pk=row.pk).update(count=F('count') + 1)


def consume():
    return drain(CONSUMER, {kind: {1: observe} for kind in OBSERVED_KINDS}, limit=100)


def task_health(now=None):
    from .autopilot052 import tasks
    now = now or timezone.now()
    enabled = tasks()
    from .task_control_m07 import CONTROL
    from campus_gigs.models import MaintenanceRun
    # One correlated latest-control query for observed rows; unrecorded enabled
    # handlers use one bounded aggregate query, not one query per handler.
    from django.db.models.fields.json import KeyTextTransform
    controls=MaintenanceRun.objects.filter(task=CONTROL).annotate(control_handler=KeyTextTransform('handler','details'),control_action=KeyTextTransform('action','details')).filter(control_action__in=['pause','resume'])
    control=controls.filter(control_handler=OuterRef('task')).order_by('-pk').values('control_action')[:1]
    recorded={row.task:row for row in OperationRun.objects.defer('summary').annotate(latest_control=Subquery(control))}
    missing=set(enabled)-set(recorded)
    from django.db.models import Max
    latest_ids=controls.filter(control_handler__in=missing).order_by().values('control_handler').annotate(latest=Max('pk')).values('latest')
    absent_paused=set(controls.filter(pk__in=latest_ids,control_action='pause').values_list('control_handler',flat=True)) if missing else set()
    results = []
    for name in sorted(set(enabled) | set(recorded)):
        row = recorded.get(name)
        state = (task_state(now, row.next_due, row.lease_until, row.failures, row.last_success, name in enabled)
                 if row else 'not yet recorded')
        if name in enabled and ((row and row.latest_control=='pause') or name in absent_paused):state='paused'
        elif name in enabled and row and not row.lease_id and row.last_error=='recovery_review_required':state='review required'
        results.append({'task': name, 'state': state, 'failures': row.failures if row else 0,
                        'last_success': row.last_success.astimezone(utc.utc).isoformat() if row and row.last_success else None,
                        'next_due': row.next_due.astimezone(utc.utc).isoformat() if row else None,
                        'lease_until': row.lease_until.astimezone(utc.utc).isoformat() if row and row.lease_until else None,
                        'error_class': row.last_error if row else ''})
    return results


def governance_health(now=None):
    now = now or timezone.now()
    pending = GovernanceRequest.objects.filter(status='pending')
    return {'pending': pending.count(), 'older_7_days': pending.filter(created_at__lt=now-timedelta(days=7)).count(),
            'older_30_days': pending.filter(created_at__lt=now-timedelta(days=30)).count(),
            'withdrawn_requests': GovernanceRequest.objects.filter(status='withdrawn').count(),
            'pending_deletion': pending.filter(kind='account_deletion').count(),
            'pending_safeguarding': pending.filter(kind='safeguarding').count(),
            'open_reports': Report.objects.filter(resolved=False).count(),
            'by_kind': list(pending.values('kind').annotate(n=Count('pk')).order_by('kind'))}


def event_health(now=None):
    now = now or timezone.now()
    receipts = EventDelivery056.objects.filter(consumer=CONSUMER)
    return {'not_enrolled': DomainEvent.objects.filter(kind__in=OBSERVED_KINDS).filter(~Exists(receipts.filter(event_id=OuterRef('pk')))).count(),
            'dead': receipts.filter(status='dead').count(),
            'due': receipts.filter(Q(status='pending', next_due__lte=now)|Q(status='running', lease_until__lte=now)).count()}
