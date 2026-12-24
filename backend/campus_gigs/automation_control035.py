"""Persistent owner requests, source health/backoff, and crash-safe worker lock."""
from datetime import timedelta
from django.utils import timezone
from .models import MaintenanceRun

CONTROL='gigs035_control'
SOURCE='gigs035_source'
DEFAULTS={'paused':False,'allow_potential':True,'interval_hours':24,'limit':40,'target':1500}

def settings_now():
    event=MaintenanceRun.objects.filter(task=CONTROL).order_by('-pk').first()
    return {**DEFAULTS,**(event.details.get('settings',{}) if event else {})}

def log_action(user, action, state):
    return MaintenanceRun.objects.create(task=CONTROL,status='success',finished_at=timezone.now(),details={'settings':state,'action':action,'owner_id':str(user.pk)})

def last_attempts(source_ids=None):
    if source_ids is not None:
        # Owner dashboard page only: at most 40 latest source-attempt queries.
        ids=list(dict.fromkeys(source_ids))
        if len(ids)>40:raise ValueError('Dashboard source page too large')
        cutoff=timezone.now()-timedelta(days=30)
        return {sid:MaintenanceRun.objects.filter(task=SOURCE,started_at__gte=cutoff,details__source_id=sid).order_by('-pk').first() for sid in ids}
    by_source={}
    for event in MaintenanceRun.objects.filter(task=SOURCE,started_at__gte=timezone.now()-timedelta(days=30)).order_by('-pk').iterator(chunk_size=500):
        sid=event.details.get('source_id')
        if sid is not None and sid not in by_source:by_source[sid]=event
    return by_source

def retry_due_at(event):
    if not event or event.status!='failed':return None
    failures=event.details.get('failures',1)
    if type(failures) is not int or failures<0:failures=1
    delay=min(72,2**min(6,failures))
    return (event.finished_at or event.started_at)+timedelta(hours=delay)


def due(source, event, now, interval=24, force=False):
    retry=retry_due_at(event)
    if retry is not None:return retry<=now
    if force:return True
    return not source.last_success or source.last_success<=now-timedelta(hours=interval)

# All callers use the original lock identity with a durable generation fence.
from .legacy_fence_r98 import worker_lock
