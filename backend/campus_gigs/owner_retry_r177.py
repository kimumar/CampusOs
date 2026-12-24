"""Reviewed one-shot priority for existing scheduled ingestion. No new network job.
The request cannot authorize a source, skip backoff, increase limits or bypass cost gates.
"""
from datetime import timedelta
from django.utils import timezone
from django.db import transaction
from .models import JobSource,SourceEvidence037,MaintenanceRun
from .automation_control035 import settings_now
from accounts.executive_action_rules_r176 import digest
TASK='gigs_owner_retry_r177'

def snapshot(source_id):
    s=JobSource.objects.get(pk=source_id)
    e=SourceEvidence037.objects.filter(source=s).first()
    r=MaintenanceRun.objects.filter(task=TASK,details__source_id=source_id).order_by('-pk').first()
    data={'id':s.pk,'enabled':s.enabled,'permitted':s.distribution_permitted,'terms_at':s.terms_checked_at.isoformat() if s.terms_checked_at else None,'source_hash':digest({'url':s.base_url,'method':s.access_method}), 'permission_expiry':e.permission_expires.isoformat() if e and e.permission_expires else None,'status':e.status if e else None,'owner_disabled':bool(e and e.details.get('owner_disabled')),'request_revision':r.pk if r else 0,'last_success':s.last_success.isoformat() if s.last_success else None,'last_error_hash':digest(s.last_error[:2000])}
    return digest(data),data

@transaction.atomic
def request(actor,source_id,reason):
    from accounts.business_m09 import owner
    from accounts.optional_cost_r98 import require_optional_budget
    owner(actor);require_optional_budget()
    JobSource.objects.select_for_update().get(pk=source_id)
    list(SourceEvidence037.objects.select_for_update().filter(source_id=source_id))
    _,d=snapshot(source_id);now=timezone.now()
    from django.utils.dateparse import parse_datetime
    if not d['enabled'] or not d['permitted'] or not d['terms_at'] or d['owner_disabled'] or not d['permission_expiry'] or parse_datetime(d['permission_expiry'])<=now or settings_now()['paused']:
        raise ValueError('Current reviewed permission and unpaused worker required')
    if MaintenanceRun.objects.filter(task=TASK,details__source_id=source_id,status='requested',started_at__gte=now-timedelta(hours=24)).exists():raise ValueError('Retry already requested')
    if MaintenanceRun.objects.filter(task=TASK,status='requested',started_at__gte=now-timedelta(hours=24)).count()>=40:raise ValueError('Retry request limit reached')
    return MaintenanceRun.objects.create(task=TASK,status='requested',details={'source_id':source_id,'actor':str(actor.pk),'reason':reason,'source_hash':d['source_hash']})

def pending(now):
    return {r.details['source_id']:r for r in MaintenanceRun.objects.filter(task=TASK,status='requested',started_at__gte=now-timedelta(hours=24)).order_by('-pk')[:40]}

def consume(row,attempt,source):
    # Existing worker owns the actual network admission; this only records the attempted request.
    if row and row.details['source_hash']==digest({'url':source.base_url,'method':source.access_method}):
        MaintenanceRun.objects.filter(pk=row.pk,status='requested').update(status='attempted',finished_at=timezone.now(),details={**row.details,'attempt_id':attempt.pk})
