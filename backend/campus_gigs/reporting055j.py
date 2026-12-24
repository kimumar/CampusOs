"""Scoped, idempotent student reports and explicit owner review."""
from django.db import transaction
from django.utils import timezone
from .models import JobReport055j,JobOpportunity

@transaction.atomic
def review(report_id,actor,*,closed):
    if not actor.is_active or not actor.is_superuser or type(closed) is not bool:raise PermissionError('Owner required')
    report=JobReport055j.objects.select_for_update().get(pk=report_id)
    if report.status!='pending':return False
    if closed:
        job=JobOpportunity.objects.select_for_update().get(pk=report.job_id)
        job.reported_closed=True;job.active=False;job.save(update_fields=['reported_closed','active'])
    report.status='confirmed_closed' if closed else 'dismissed'
    report.reviewed_by=actor;report.reviewed_at=timezone.now();report.save(update_fields=['status','reviewed_by','reviewed_at'])
    return True
