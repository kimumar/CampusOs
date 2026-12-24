"""Per-handler control using existing durable operation claims and audit rows.
Commands affect only configured Autopilot handlers, not OS schedules or provider flags.
"""
from contextvars import ContextVar
from contextlib import contextmanager
from datetime import timedelta
from django.db import transaction, connection, OperationalError
from django.utils import timezone
from django.db.models import Q, F
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.http import HttpResponseForbidden,HttpResponseBadRequest
from django.shortcuts import render,redirect
from campus_gigs.models import MaintenanceRun
from accounts.worker_run056y import WorkerStop
from .models import OperationRun

ACTIVE=ContextVar('cw_internal_task_m07',default=None)
class TaskStop(WorkerStop):pass
CONTROL='cw_m07_handler_control'
HISTORY='cw_m07_handler_run'
# These safety duties must not be disabled independently of the global maintenance window.
PROTECTED={'infrastructure_evidence_review_r115','autonomous_worker_supervision_m17','ambassador_eligibility_supervision_m12','worker_claim_supervision_m08','maintenance','recovery_verification','operational_event_aggregation','finance','finance_exception_monitor','bank_statement_match','student_referral_recovery_review','reward_capture_evidence_m13','reward_evidence_accrual_m14','reward_refund_reconciliation_m14','trust_incident_scan','trust_incident_remediation','provider_checkout_reconciliation','paystack_live_renewal_reconciliation','paystack_agreement_reconciliation','google_live_purchase_reconciliation','google_known_order_reconciliation','google_recent_void_reconciliation','google_earned_revenue_reconciliation','google_itemised_earned_r46','google_itemised_rewards_r47','google_earnings_ingestion_r47','google_live_notification_reconciliation','google_sandbox_notification_reconciliation','google_unmatched_notification_reconciliation','push_delivery','provider_receipt_audit','provider_case_review','provider_settlement_proposals','trust_apple_risk'}

def paused(name):
    row=MaintenanceRun.objects.filter(task=CONTROL,details__handler=name,details__action__in=['pause','resume']).order_by('-pk').first()
    return bool(row and row.details['action']=='pause')

@transaction.atomic
def checkpoint_task():
    active=ACTIVE.get()
    if active is None:return
    name,lease,run_id,fence,host_id,host_fence=active
    from django.conf import settings
    if getattr(settings,'CW_M17_HOST_FENCING_REQUIRED',False) and not host_fence:raise TaskStop('Required host epoch missing')
    now=timezone.now()
    current=OperationRun.objects.filter(task=name,lease_id=lease,lease_fencing_token=fence,lease_host=host_id,lease_until__gt=now)
    if host_fence:
        current=current.filter(lease_host_fencing_token=host_fence)
        from .models import HostSupervisorLeaseM17
        host_row=HostSupervisorLeaseM17.objects.select_for_update().filter(
            scope='host:'+host_id,host_id=host_id,fencing_token=host_fence,
            state='active',lease_until__gt=now).first()
        if host_row is None:raise TaskStop('Host supervisor fencing token lost or expired')
    if not current.exists():raise TaskStop('Task claim lost or expired')
    if MaintenanceRun.objects.filter(task=CONTROL,details__handler=name,details__action='stop',details__lease=lease).exists():raise TaskStop('Owner requested task stop')
    # Durable progress timestamp, not independent proof of process liveness.
    event=MaintenanceRun.objects.filter(pk=run_id,status='running').first()
    if event:
        from django.utils.dateparse import parse_datetime
        prior=parse_datetime(event.details['checkpoint_at'])
        if prior is None or now-prior>=timedelta(seconds=30):
            updated=current.update(lease_until=now+timedelta(minutes=30))
            if updated!=1:raise TaskStop('Task claim lost during renewal')
            MaintenanceRun.objects.filter(pk=run_id,status='running').update(details={**event.details,'checkpoint_at':now.isoformat()})

def assert_task_write():
    """Serialize handler mutations against takeover of both host and task epochs."""
    active=ACTIVE.get()
    if active is None:raise TaskStop('Task write has no current claim')
    if not connection.in_atomic_block:raise RuntimeError('Task write requires transaction')
    name,lease,run_id,fence,host_id,host_fence=active
    from django.conf import settings
    if getattr(settings,'CW_M17_HOST_FENCING_REQUIRED',False) and not host_fence:raise TaskStop('Required host epoch missing')
    if host_fence:
        from .models import HostSupervisorLeaseM17
        host=HostSupervisorLeaseM17.objects.select_for_update().filter(
            scope='host:'+host_id,host_id=host_id,fencing_token=host_fence,state='active').first()
        if host is None or host.lease_until<=timezone.now():raise TaskStop('Host write fence lost or expired')
    # The conditional no-op UPDATE acquires an actual database write lock,
    # including SQLite (where select_for_update is not a row lock).
    current=OperationRun.objects.filter(task=name,lease_id=lease,lease_fencing_token=fence,
        lease_host=host_id,lease_host_fencing_token=host_fence,lease_until__gt=timezone.now())
    if connection.vendor=='postgresql':
        locked=current.select_for_update().only('lease_until').first()
        if locked is None or locked.lease_until<=timezone.now():raise TaskStop('Task write fence lost or expired')
    else:
        if current.update(lease_fencing_token=F('lease_fencing_token'))!=1:raise TaskStop('Task write fence lost or expired')
        if not current.filter(lease_until__gt=timezone.now()).exists():raise TaskStop('Task expired while acquiring write fence')
    if host_fence and host.lease_until<=timezone.now():raise TaskStop('Host expired while acquiring write fence')
    if MaintenanceRun.objects.filter(task=CONTROL,details__handler=name,details__action='stop',details__lease=lease).exists():raise TaskStop('Owner requested task stop')


@contextmanager
def track(name,lease,fencing_token=None):
    if ACTIVE.get() is not None:raise TaskStop('Nested task tracking refused')
    claim_row=OperationRun.objects.filter(task=name,lease_id=lease).first()
    if claim_row is None:raise TaskStop('Task claim missing before tracking')
    fence=int(fencing_token if fencing_token is not None else claim_row.lease_fencing_token)
    host_id=claim_row.lease_host
    host_fence=int(claim_row.lease_host_fencing_token or 0)
    if claim_row.lease_fencing_token!=fence or claim_row.lease_until is None or claim_row.lease_until<=timezone.now():raise TaskStop('Task fencing token is stale')
    from .worker_receipts_r111 import active_receipt,mark_returned,mark_started
    with transaction.atomic():
        event=active_receipt(claim_row)
        if event.details.get('handler_returned'):raise TaskStop('Handler already returned; finalize its claim instead')
    token=ACTIVE.set((name,lease,event.pk,fence,host_id,host_fence))
    try:
        from .worker_write_fence_r110 import writer_scope
        with writer_scope(assert_task_write):
            checkpoint_task();mark_started(event.pk)
            returned={}
            yield returned
            from accounts.worker_run056y import checkpoint
            checkpoint()
            if returned:mark_returned(event.pk,returned)
            else:mark_returned(event.pk)
    finally:
        ACTIVE.reset(token)

def _record_completion(current,finished,interval,summary,status):
    from .worker_receipts_r111 import finish_receipt
    next_due=finished+timedelta(seconds=interval)
    if status=='success':
        finish_receipt(current,finished,'success',next_due=next_due)
        current.last_success=finished
    else:finish_receipt(current,finished,status,next_due=next_due)
    current.next_due=next_due
    current.lease_until=None;current.lease_id=''
    current.failures=min(current.failures+1,30) if status=='partial' else 0
    current.last_error='' if status in ('success','idle') else status
    current.summary=summary
    current.save(update_fields=['last_success','next_due','lease_until','lease_id','failures','last_error','summary'])


def _recover_expired(row,at):
    from .worker_receipts_r111 import receipt_query,recovery_disposition,abandon_receipt
    receipts=list(receipt_query(row).select_for_update().order_by('-pk')[:2])
    if len(receipts)!=1:
        row.lease_id='';row.lease_until=None;row.last_error='recovery_review_required'
        row.save(update_fields=['lease_id','lease_until','last_error'])
        MaintenanceRun.objects.create(task=HISTORY,status='review_required',finished_at=at,details={'handler':row.task,'reason':'missing_or_duplicate_receipt'})
        return True
    receipt=receipts[0];disposition=recovery_disposition(receipt.details)
    if disposition=='retry':
        abandon_receipt(row,at)
        return False
    if disposition=='finalize' and receipt.status=='running':
        _record_completion(row,at,receipt.details['result_interval'],receipt.details['result_summary'],receipt.details['result_outcome'])
    else:
        # Missing outcome or interrupted execution may have caused external effects.
        # Do not automatically rerun it. Owner must inspect evidence and explicitly
        # request a new run; never interpret a review hold as a successful task.
        receipt.status='review_required';receipt.finished_at=at;receipt.save(update_fields=['status','finished_at'])
        row.lease_id='';row.lease_until=None;row.last_error='recovery_review_required'
        row.save(update_fields=['lease_id','lease_until','last_error'])
    return True


@transaction.atomic
def claim(name,at,lease):
    from django.conf import settings
    from .host_supervision_m17 import host_identity
    from .worker_recovery_rules_r111 import claim_time
    from .worker_receipts_r111 import abandon_receipt,start_receipt
    at=claim_time(at,timezone.now())
    host_id=host_identity();host_fence=0;host=None
    if getattr(settings,'CW_M17_HOST_FENCING_REQUIRED',False):
        if connection.vendor!='postgresql':return None
        from .models import HostSupervisorLeaseM17
        host=HostSupervisorLeaseM17.objects.select_for_update().filter(scope='host:'+host_id,host_id=host_id,state='active').first()
        if host is None or host.lease_until<=max(at,timezone.now()):return None
        host_fence=host.fencing_token
    row,_=OperationRun.objects.get_or_create(task=name,defaults={'next_due':at})
    row=OperationRun.objects.select_for_update().get(pk=row.pk)
    if paused(name) or row.last_error=='recovery_review_required':return None
    at=timezone.now()
    if host is not None and host.lease_until<=max(at,timezone.now()):return None
    # Takeover of an expired claim is serialized with the new claim and receipt.
    if row.next_due<=at and row.lease_until and row.lease_until<=at:
        if _recover_expired(row,at):return None
    updated=OperationRun.objects.filter(pk=row.pk,next_due__lte=at).filter(Q(lease_until__isnull=True)|Q(lease_until__lte=at)).update(
        lease_id=lease,lease_until=at+timedelta(minutes=30),lease_fencing_token=F('lease_fencing_token')+1,
        lease_host=host_id,lease_host_fencing_token=int(host_fence or 0))
    if updated!=1:return None
    row.refresh_from_db(fields=['lease_id','lease_until','lease_fencing_token','lease_host','lease_host_fencing_token','failures','next_due'])
    start_receipt(row,at)
    return row

@transaction.atomic
def complete_claim(row, lease, *, finished, interval, summary):
    """Atomically fence final success against both worker and host lease epochs."""
    from .models import HostSupervisorLeaseM17
    if type(interval) is not int or interval<1:raise ValueError('Invalid task interval')
    if finished>timezone.now():return False
    if row.lease_host_fencing_token:
        host=HostSupervisorLeaseM17.objects.select_for_update().filter(
            scope='host:'+row.lease_host, host_id=row.lease_host,
            fencing_token=row.lease_host_fencing_token, state='active', lease_until__gt=finished).first()
        if host is None:return False
    current=OperationRun.objects.select_for_update().filter(
        pk=row.pk, task=row.task, lease_id=lease,
        lease_fencing_token=row.lease_fencing_token, lease_host=row.lease_host,
        lease_host_fencing_token=row.lease_host_fencing_token, lease_until__gt=finished).first()
    if current is None or current.lease_until<=timezone.now():return False
    from django.conf import settings
    if getattr(settings,'CW_M17_HOST_FENCING_REQUIRED',False) and not row.lease_host_fencing_token:return False
    if row.lease_host_fencing_token and host.lease_until<=timezone.now():return False
    if MaintenanceRun.objects.filter(task=CONTROL,details__handler=row.task,details__action='stop',details__lease=lease).exists():return False
    from .worker_receipts_r111 import active_receipt
    from .worker_recovery_rules_r111 import classify_receipt
    receipt=active_receipt(current)
    compact,digest,status=classify_receipt(summary,current.task)
    if receipt.details.get('handler_returned') is not True:raise RuntimeError('Cannot certify completion before handler returned')
    if 'result_digest' not in receipt.details:raise RuntimeError('Missing durable handler outcome; review required')
    if 'result_digest' in receipt.details and (receipt.details['result_digest']!=digest or receipt.details['result_interval']!=interval or receipt.details.get('result_outcome')!=status):raise ValueError('Handler outcome differs from durable evidence')
    if not digest or summary is None:summary=compact
    _record_completion(current,timezone.now(),interval,summary,status)
    return True


@transaction.atomic
def release_claim(row, lease, *, next_due, failures=None, last_error=None, outcome='interrupted'):
    """Release only the exact current claim; a lost host fence leaves it to expire safely."""
    from .models import HostSupervisorLeaseM17
    now=timezone.now()
    from django.conf import settings
    if outcome not in ('interrupted','failed'):raise ValueError('Invalid task release outcome')
    if getattr(settings,'CW_M17_HOST_FENCING_REQUIRED',False) and not row.lease_host_fencing_token:return False
    if row.lease_host_fencing_token:
        host=HostSupervisorLeaseM17.objects.select_for_update().filter(
            scope='host:'+row.lease_host, host_id=row.lease_host,
            fencing_token=row.lease_host_fencing_token, state='active', lease_until__gt=now).first()
        if host is None:return False
    current=OperationRun.objects.select_for_update().filter(
        pk=row.pk, task=row.task, lease_id=lease,
        lease_fencing_token=row.lease_fencing_token, lease_host=row.lease_host,
        lease_host_fencing_token=row.lease_host_fencing_token).first()
    if current is None or current.lease_until is None or current.lease_until<=timezone.now():return False
    if row.lease_host_fencing_token and host.lease_until<=timezone.now():return False
    from .worker_receipts_r111 import finish_receipt,active_receipt,recovery_disposition
    receipt=active_receipt(current)
    if receipt.details.get('handler_returned') is True:
        if recovery_disposition(receipt.details)=='finalize':
            _record_completion(current,now,receipt.details['result_interval'],receipt.details['result_summary'],receipt.details['result_outcome'])
            return True
        receipt.status='review_required';receipt.finished_at=now;receipt.save(update_fields=['status','finished_at'])
        current.lease_until=None;current.lease_id='';current.last_error='recovery_review_required'
        current.save(update_fields=['lease_until','lease_id','last_error']);return True
    if receipt.details.get('handler_started') is not False and current.task not in {'maintenance','briefing','public_source_cache_prune','finance_exception_monitor','worker_claim_supervision_m08','infrastructure_evidence_review_r115'}:
        receipt.status='review_required';receipt.finished_at=now
        receipt.details={**receipt.details,'error_class':(last_error or outcome)[:100]}
        receipt.save(update_fields=['status','finished_at','details'])
        current.lease_until=None;current.lease_id='';current.last_error='recovery_review_required'
        current.save(update_fields=['lease_until','lease_id','last_error']);return True
    finish_receipt(current,now,outcome,last_error or '',next_due=next_due)
    current.next_due=next_due;current.lease_until=None;current.lease_id=''
    fields=['next_due','lease_until','lease_id']
    if failures is not None:current.failures=failures;fields.append('failures')
    if last_error is not None:current.last_error=last_error;fields.append('last_error')
    current.save(update_fields=fields)
    return True


@transaction.atomic
def control(actor,name,action,configured,*,reviewed=False):
    if not (actor.is_active and actor.is_staff and actor.is_superuser):raise PermissionError('Owner required')
    if name not in configured or action not in ('start','stop','pause','resume'):raise ValueError('Unconfigured task or action')
    if name in PROTECTED and action in ('pause','resume'):raise ValueError('Safety-critical schedule cannot be paused; a graceful current-run stop remains available')
    from accounts import worker_run056y
    lock=worker_run056y.maintenance_lock_path()
    if lock and lock.is_file():raise ValueError('Installation maintenance active')
    now=timezone.now();row,_=OperationRun.objects.get_or_create(task=name,defaults={'next_due':now})
    row=OperationRun.objects.select_for_update().get(pk=row.pk)
    # Serialize with claims on PostgreSQL; SQLite concurrent writes fail rather than retry.
    # Stale leases are not a proof of an active process, so no stop can target them.
    active=bool(row.lease_id and row.lease_until and row.lease_until>now)
    is_paused=paused(name)
    if action=='stop':
        if not active:raise ValueError('No current claim')
        if MaintenanceRun.objects.filter(task=CONTROL,details__handler=name,details__action='stop',details__lease=row.lease_id).exists():return
    elif action=='start':
        if active or is_paused:raise ValueError('Resume a paused task first; active tasks cannot be duplicated')
        row.next_due=now
        if row.last_error=='recovery_review_required':
            if reviewed is not True:raise ValueError('Review uncertain execution and confirm before starting')
            row.last_error='';row.save(update_fields=['next_due','last_error'])
        else:row.save(update_fields=['next_due'])
    elif action=='pause':
        if active or is_paused:raise ValueError('Only idle enabled tasks can be paused')
        # Force an actual SQLite write within the same transaction as the audit.
        row.save(update_fields=['next_due'])
    elif action=='resume':
        if active or not is_paused:raise ValueError('Only idle paused tasks can be resumed')
        row.save(update_fields=['next_due'])
    MaintenanceRun.objects.create(task=CONTROL,status='requested' if action in ('start','stop') else 'confirmed',finished_at=now,details={'handler':name,'action':action,'lease':row.lease_id if action=='stop' else '', 'owner_id':str(actor.pk),'recovery_review_acknowledged':reviewed is True})

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def dashboard(request):
    from .autopilot052 import tasks
    from .owner_mfa055d import verified
    from .models import OwnerMFA
    from django.conf import settings
    import time
    if not(request.user.is_active and request.user.is_staff and request.user.is_superuser):return HttpResponseForbidden()
    configured=tasks();now=timezone.now()
    if request.method=='POST':
        # Local development console uses verified loopback only; production needs fresh MFA + HTTPS.
        local=settings.DEBUG and request.META.get('REMOTE_ADDR') in ('127.0.0.1','::1')
        strong=request.is_secure() and settings.CW_OWNER_MFA_REQUIRED and verified(request,OwnerMFA.objects.filter(user=request.user).first()) and time.time()-request.session['cw_owner_mfa']['at']<=300
        if not(local or strong):return HttpResponseForbidden('Fresh owner authorization required.')
        if request.POST.get('confirm')!='yes':return HttpResponseBadRequest('Confirm task command.')
        try:
            with transaction.atomic():
                from .owner_mfa055d import locked_owner_write,current_privilege
                if local:
                    actor=current_privilege(request.user,lock=True)
                    if actor is None or not actor.is_staff or not actor.is_superuser:return HttpResponseForbidden('Owner authorization changed.')
                elif not locked_owner_write(request):return HttpResponseForbidden('Owner authorization changed.')
                control(request.user,request.POST.get('handler'),request.POST.get('action'),configured,reviewed=request.POST.get('reviewed')=='yes')
        except (ValueError,PermissionError,OperationalError):return HttpResponseBadRequest('Task command refused; refresh status and check maintenance, claim and schedule.')
        return redirect('cw_internal_tasks_m07')
    rows=[]
    for name,(interval,_) in sorted(configured.items()):
        row=OperationRun.objects.filter(task=name).first();history=list(MaintenanceRun.objects.filter(task=HISTORY,details__handler=name).order_by('-pk')[:5]);active=bool(row and row.lease_id and row.lease_until and row.lease_until>now)
        rows.append({'name':name,'interval':interval,'row':row,'paused':paused(name),'active':active,'protected':name in PROTECTED,'history':history})
    return render(request,'accounts/internal_tasks_m07.html',{'rows':rows})
