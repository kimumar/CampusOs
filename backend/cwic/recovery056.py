"""Bounded repair and persisted recovery evidence. No external side effects."""
import secrets
from django.db import transaction
from django.utils import timezone
from django.db.models import Q
from .models import AutopilotCycle056, TaskRecovery056, ReplayApproval056, OperationRun, EventDelivery056, PublicSourceCache056
from .recovery_rules056 import heartbeat_state, verified_task, replay_supported, verified_replay, corrupt_cache
from .operations_rules056 import task_state
from .operations_intelligence056 import CONSUMER
from .source_fetch051 import MAX_BYTES


@transaction.atomic
def begin_cycle():
    from .worker_receipts_r111 import begin_cycle_receipt
    token=secrets.token_hex(16);at=timezone.now()
    AutopilotCycle056.objects.update_or_create(pk=1,defaults={'token':token,'started_at':at,'finished_at':None})
    begin_cycle_receipt(token,at)
    return token


@transaction.atomic
def finish_cycle(token, results=None, *, error=''):
    from .worker_receipts_r111 import end_cycle_receipt
    at=timezone.now()
    row=AutopilotCycle056.objects.select_for_update().filter(pk=1,token=token,finished_at__isnull=True).first()
    if row is None:return False
    if not end_cycle_receipt(token,at,results if results is not None else {},error):return False
    # A failed/interrupted pass is terminal evidence, not completed-cycle evidence.
    if not error:
        row.finished_at=at;row.save(update_fields=['finished_at'])
    return True


def cycle_health(now=None):
    from campus_gigs.models import MaintenanceRun
    from .worker_receipts_r111 import CYCLE_HISTORY
    now=now or timezone.now(); row=AutopilotCycle056.objects.filter(pk=1).first()
    receipt=MaintenanceRun.objects.filter(task=CYCLE_HISTORY,details__token=row.token).order_by('-pk').first() if row else None
    state=heartbeat_state(now,row.started_at if row else None,row.finished_at if row else None)
    if receipt and receipt.status in ('partial','failed','interrupted','abandoned'):
        state='cycle '+receipt.status
    return {'state':state,'receipt_status':receipt.status if receipt else 'legacy_unverified',
            'receipt_counts':receipt.details.get('counts',{}) if receipt else {},
            'started_at':row.started_at.isoformat() if row else None,'finished_at':row.finished_at.isoformat() if row and row.finished_at else None}


@transaction.atomic
def observe_task(name, enabled, now=None):
    # Serialize against scheduler row updates; never clear or steal a running lease here.
    now=now or timezone.now(); row=OperationRun.objects.select_for_update().filter(task=name).first()
    if row is None or not enabled: return None
    state=task_state(now,row.next_due,row.lease_until,row.failures,row.last_success,True)
    episode=TaskRecovery056.objects.select_for_update().filter(task=name).first()
    if state in ('abandoned lease','retry due','retry waiting','overdue'):
        if episode is None or episode.verified_at is not None:
            TaskRecovery056.objects.update_or_create(task=name,defaults={'observed_at':now,'diagnosis':state,'verified_at':None,'success_at':None})
        return 'open'
    if episode and episode.verified_at is None and verified_task(now,episode.observed_at,row.last_success,row.failures,row.lease_until):
        from campus_gigs.models import MaintenanceRun
        from .worker_receipts_r111 import HISTORY
        if not MaintenanceRun.objects.filter(task=HISTORY,details__handler=name,details__receipt_version=1,details__handler_returned=True,details__completion='success',status='success',finished_at=row.last_success).exists():
            return 'open'
        episode.verified_at=now;episode.success_at=row.last_success;episode.save(update_fields=['verified_at','success_at'])
        return 'verified'
    return None


def repair_cache():
    # Only disposable public cache; 32 fixed slots. Lock each row and re-check before deleting.
    repaired=0; confirmed=0
    for slot in list(PublicSourceCache056.objects.order_by('slot').values_list('slot',flat=True)[:32]):
        with transaction.atomic():
            row=PublicSourceCache056.objects.select_for_update().filter(pk=slot).first()
            if row and corrupt_cache(bytes(row.body),row.digest,MAX_BYTES):
                row.delete(); repaired+=1
                confirmed+=int(not PublicSourceCache056.objects.filter(pk=slot).exists())
    return {'corrupt_cache_removed':repaired,'absence_verified_in_transaction':confirmed}


@transaction.atomic
def approve_replay(actor, pk):
    if not (actor.is_active and actor.is_staff and actor.is_superuser):raise PermissionError('Owner required')
    from .resource_admission_r119 import lock
    lock('queue:'+CONSUMER)
    row=EventDelivery056.objects.select_for_update().select_related('event').filter(pk=pk).first()
    if not row or not replay_supported(row.consumer,row.event.kind,row.event.version,row.status):raise ValueError('Unsupported or non-dead receipt')
    if ReplayApproval056.objects.filter(receipt=row).exists():raise ValueError('Replay already authorized once')
    approval=ReplayApproval056.objects.create(receipt=row,approved_by=actor)
    from .event_delivery056 import replay_dead
    if not replay_dead(row.pk,CONSUMER):raise ValueError('Receipt changed')
    return approval


def sweep():
    from .autopilot052 import tasks
    from .task_control_m07 import paused
    now=timezone.now(); result=repair_cache(); enabled=tasks()
    result['task_recoveries_verified']=sum(observe_task(name,True,now)=='verified' for name in enabled if name!='recovery_verification' and not paused(name))
    # Only completed post-approval receipts qualify. Failed/requeued receipts remain visible.
    ids=list(ReplayApproval056.objects.filter(verified_at__isnull=True,receipt__status='done').order_by('pk').values_list('pk',flat=True)[:100])
    count=0
    for pk in ids:
        with transaction.atomic():
            approval=ReplayApproval056.objects.select_for_update().select_related('receipt').get(pk=pk)
            if approval.verified_at is None and verified_replay(now,approval.approved_at,approval.receipt.completed_at,approval.receipt.status):
                approval.verified_at=now;approval.save(update_fields=['verified_at']);count+=1
    result['replays_verified']=count
    return result
