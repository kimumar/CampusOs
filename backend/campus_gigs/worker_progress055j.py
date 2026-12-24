from django.utils import timezone
from django.utils.dateparse import parse_datetime
from .models import MaintenanceRun
from .recruitment055j import progress_state

SUBTASKS=('gigs035_source','gigs045_recovery_attempt','gigs055j_employer_expansion','gigs038_search_attempt')

def worker_progress(run,now=None):
    if run is None:return {'state':'not_recorded','age_seconds':None,'last_progress':None}
    now=now or timezone.now();last=run.started_at
    try:
        point=parse_datetime((run.details or {}).get('stage_at',''))
        if point and timezone.is_aware(point) and run.started_at<=point<=now:last=max(last,point)
    except (ValueError,TypeError):pass
    if run.finished_at is None:
        sub=MaintenanceRun.objects.filter(task__in=SUBTASKS,started_at__gte=run.started_at,finished_at__isnull=False,finished_at__lte=now).order_by('-finished_at').values_list('finished_at',flat=True).first()
        if sub:last=max(last,sub)
    return {**progress_state(run.status,run.started_at,last,run.finished_at,now),'last_progress':last.isoformat()}
