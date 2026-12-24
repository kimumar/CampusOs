"""Bounded durable heartbeat/lease diagnostics; no PID kill or lease theft."""
from datetime import timedelta
from django.utils import timezone
from django.db import transaction
from campus_gigs.models import MaintenanceRun
from .models import OperationRun,DomainEvent
from .services import record_event
from .task_control_m07 import HISTORY

def observe(limit=100):
    from django.db.models import Exists,OuterRef,CharField,Value
    from django.db.models.functions import Cast,Concat
    from accounts.worker_run056y import checkpoint
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('Invalid supervision batch')
    now=timezone.now();count=0
    reviewed=DomainEvent.objects.filter(key=Concat(Value('worker:stale-claim-observed:'),Cast(OuterRef('pk'),CharField())))
    for event in MaintenanceRun.objects.filter(task=HISTORY,status='running',started_at__lt=now-timedelta(minutes=30)).annotate(observed=Exists(reviewed)).filter(observed=False).order_by('pk')[:limit]:
        checkpoint()
        with transaction.atomic():
            row=OperationRun.objects.select_for_update().filter(task=event.details.get('handler')).first()
            if row and row.lease_id==event.details.get('lease') and row.lease_until and row.lease_until>now:continue
            # Row lock + conditional terminal update: never overwrite a real finish.
            if event.details.get('handler_started') is False and not event.details.get('handler_returned'):
                if MaintenanceRun.objects.filter(pk=event.pk,status='running',finished_at__isnull=True).update(status='abandoned',finished_at=now)!=1:continue
            # Started/returned receipts remain recoverable until the fenced
            # scheduler finalizes or quarantines them; do not overwrite them.
            # Keep the claim untouched; abandoned is not confirmed process death.
            key=f'worker:stale-claim-observed:{event.pk}'
            if DomainEvent.objects.filter(key=key).exists():continue
            record_event(key=key,kind='operations.stale_claim_observed',payload={'handler':event.details.get('handler',''),'run':event.pk,'state':'unconfirmed','auto_restarted':False});count+=1
    return {'observations':count,'process_death_confirmed':False,'leases_cleared':0}
