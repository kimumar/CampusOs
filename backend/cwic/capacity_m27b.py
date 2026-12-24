"""Versioned owner capacity controls using the existing event journal and DB gates.
No extra worker, queue broker, provider, account transcript or model.
"""
from contextlib import contextmanager
from time import monotonic
import secrets
from .capacity_rules_m27b import DEFAULT,LANES,validated,require_publishable,effective,lane_allowed,queue_slot,TARGET_DEFAULT,validated_targets,conservative_profile,stored_targets,TARGET_REVISION,activation_limits,activated_policy,validate_activation_attestation
from .adaptive_compute_rules_m35a import InferenceQueueError
POLICY='cwic.compute_policy_m27b'
GATE='m27b-compute-policy'
QUEUE='m27b-compute-queue:'
COOLDOWN='m27b-compute-cooldown'
OPTIONAL_COOLDOWN='m27b-compute-cooldown:optional'
METRICS=('admitted','denied','completed','failed','elapsed_ms','local_authorized','backend_logical','verified_reuse','offline_reported','offline_prepaid')


def configuration():
    from .models import DomainEvent
    row=DomainEvent.objects.filter(kind=POLICY).order_by('-pk').first()
    if row is None:return 0,dict(DEFAULT),validated_targets(TARGET_DEFAULT)
    activation=row.payload.get('activation')
    ceilings=activation_limits(activation['limits']) if activation is not None else None
    return row.pk,validated(row.payload['policy'],activated=ceilings),stored_targets(row.payload.get('targets'),row.payload.get('target_revision'))


def current():
    revision,policy,_=configuration()
    return revision,policy


def publish(actor,expected,policy,reason,*,targets=None):
    from django.db import transaction
    from accounts.business_m09 import owner
    from accounts.models import StudentUser
    from .resource_admission_r119 import lock
    from .models import DomainEvent
    from uuid import uuid4
    if policy is None and targets is None:raise ValueError('No policy change')
    if targets is not None:targets=validated_targets(targets)
    if type(expected) is not int or expected<0:raise ValueError('Invalid expected revision')
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Review reason required')
    with transaction.atomic():
        lock(GATE)
        owner(StudentUser.objects.get(pk=actor.pk))
        revision,active,proposed=configuration()
        if revision!=expected:raise ValueError('Policy changed')
        previous=DomainEvent.objects.filter(kind=POLICY).order_by('-pk').first()
        activation=previous.payload.get('activation') if previous else None
        if policy is not None:policy=require_publishable(policy,activated=activation_limits(activation['limits']) if activation else None)
        return DomainEvent.objects.create(key='m27b-capacity:'+uuid4().hex,kind=POLICY,payload={'policy':active if policy is None else policy,'targets':proposed if targets is None else targets,'target_revision':TARGET_REVISION,'actor':str(actor.pk),'reason':reason.strip(),**({'activation':activation} if activation else {})})


def profile_seconds(profile,calibrated):
    if calibrated is None:return 120
    return conservative_profile(profile,calibrated,configuration()[2])


def checked_capacity(measured):
    revision,p=current();return effective(measured,p),revision


def permit(lane):
    revision,p=current()
    if lane=='staging_benchmark':
        if p['shutdown']:raise ValueError('Owner emergency stop')
        return revision
    if lane in ('owner_optional','support_optional'):
        if not lane_allowed(p,'career_discovery'):raise ValueError('No released optional allocation')
        return revision
    if not lane_allowed(p,lane):raise ValueError('Owner capacity policy denies inference')
    return revision


def health_check(lane):
    from django.db import transaction
    from django.utils import timezone
    from accounts.optional_cost_r98 import require_optional_budget
    from .resource_limits_r98 import optional_resource_check
    from .resource_admission_r119 import lock
    from .models import ResourceAdmissionR119
    permit(lane)
    require_optional_budget()
    now=int(timezone.now().timestamp())
    keys=[COOLDOWN] if lane=='paid_academic' else [COOLDOWN,OPTIONAL_COOLDOWN]
    if ResourceAdmissionR119.objects.filter(pk__in=keys,window__gt=now).exists():raise ValueError('Resource cooldown active')
    try:optional_resource_check(lane=lane)
    except (ValueError,OSError,RuntimeError):
        # Do not write a cooldown inside a potentially rollbackable reservation.
        if transaction.get_autocommit():
            with transaction.atomic(durable=True):
                row=lock(COOLDOWN if lane=='paid_academic' else OPTIONAL_COOLDOWN);row.window=max(row.window,now+current()[1]['cooldown_seconds']);row.save(update_fields=['window'])
        raise


def _metric(lane,metric,amount=1):
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    if lane not in LANES or metric not in METRICS or type(amount) is not int or not 1<=amount<=180000:return
    day=int(timezone.now().timestamp())//86400
    with transaction.atomic():
        row=lock('m27b-metric:'+lane+':'+metric)
        if row.window>day:raise ValueError('Telemetry clock regressed')
        row.reserved_bytes=min(2**63-1,(row.reserved_bytes if row.window==day else 0)+amount);row.window=day
        row.save(update_fields=['window','reserved_bytes'])


def telemetry(lane,metric,amount=1):
    # Telemetry failure cannot grant authority or mask an original exception.
    from django.db import DatabaseError
    try:_metric(lane,metric,amount)
    except (DatabaseError,ValueError,RuntimeError):pass


def sampled_logical_metric(lane,metric,request_id):
    # One in sixteen requests, stable on retry, no additional client report.
    from .ai_quota_rules_m25b import require_request_id
    if metric not in ('local_authorized','backend_logical','verified_reuse'):return
    request_id=require_request_id(request_id)
    if request_id[-1]=='0':telemetry(lane,metric)


@contextmanager
def ticket(lane):
    """Short bounded waiting room for authenticated Plus; optional work never queues.
    Fixed eight keys, expiry after process death, token-checked release.
    """
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .career_ai_r139 import paid_demand
    from .models import ResourceAdmissionR119
    revision=permit(lane);p=current()[1]
    if lane!='paid_academic':yield 0;return
    paid_demand()
    if not p['queue_limit'] or not p['wait_seconds']:yield 0;return
    now=int(timezone.now().timestamp());token=secrets.randbelow(2**63-1)+1
    with transaction.atomic(durable=True):
        lock(QUEUE+'gate')
        rows={int(r.key.rsplit(':',1)[1]):r.window for r in ResourceAdmissionR119.objects.filter(key__in=[QUEUE+str(i) for i in range(8)])}
        slot=queue_slot([rows.get(i,0) for i in range(8)],now,p['queue_limit'])
        if slot is None:raise ValueError('Shared Plus waiting room full')
        row=lock(QUEUE+str(slot));row.window=now+p['wait_seconds']+2;row.reserved_bytes=token;row.save(update_fields=['window','reserved_bytes'])
    try:yield p['wait_seconds']
    finally:
        with transaction.atomic(durable=True):
            row=lock(QUEUE+str(slot))
            if row.reserved_bytes==token:row.window=0;row.reserved_bytes=0;row.save(update_fields=['window','reserved_bytes'])


def snapshot():
    from django.utils import timezone
    from accounts.infra_budget_r96 import current_budget
    from .models import ResourceAdmissionR119
    from .inference_budget_r158 import GLOBAL_KEY,GLOBAL_LANE_KEYS
    day=int(timezone.now().timestamp())//86400
    from .inference_gateway_r136 import MODEL_SLOT_KEY
    now=int(timezone.now().timestamp())
    keys=[GLOBAL_KEY,*GLOBAL_LANE_KEYS.values(),COOLDOWN,OPTIONAL_COOLDOWN,MODEL_SLOT_KEY,*[QUEUE+str(i) for i in range(8)],*['m27b-metric:'+l+':'+m for l in LANES for m in METRICS]]
    rows={r.key:r for r in ResourceAdmissionR119.objects.filter(key__in=keys)}
    def used(k):return rows[k].reserved_bytes if k in rows and rows[k].window==day else 0
    rev,p,targets=configuration()
    from .models import DomainEvent
    event=DomainEvent.objects.filter(kind=POLICY,pk=rev).first() if rev else None
    active_targets=bool(event and event.payload.get('activation'))
    from .inference_budget_r158 import capacity, residual_status
    from .model_policy_r99 import configured_policy
    # Advisory owner display: absent/invalid measured evidence is not capacity.
    residual={'effective_daily_seconds':None,'residual_max_seconds':None,'residual_used_seconds':used(GLOBAL_LANE_KEYS['free_promo']),'residual_remaining_seconds':None,'total_reserved_seconds':used(GLOBAL_KEY)}
    try:
        measured,identity=capacity(configured_policy())
        if identity[1]!=rev:raise ValueError('Capacity revision changed')
        residual=residual_status(measured,records=rows,day=day)
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):pass
    from django.conf import settings
    from shutil import disk_usage
    try:
        disk=disk_usage(settings.BASE_DIR);storage={'host_total_bytes':disk.total,'host_free_bytes':disk.free,'server_chat_transcript_storage':False}
    except OSError:storage={'host_total_bytes':None,'host_free_bytes':None,'server_chat_transcript_storage':False}
    from .resource_limits_r98 import optional_resource_check
    try:optional_resource_check();resource_state='within admission thresholds'
    except (ValueError,OSError,RuntimeError):resource_state='pressure or unknown resource evidence'
    return {'residual':residual,'storage':storage,'resource_state':resource_state,'queue_depth':sum(rows[k].window>now and getattr(rows[k],'inference_meta',{}).get('state','queued')=='queued' for k in [QUEUE+str(i) for i in range(8)] if k in rows),'model_busy':MODEL_SLOT_KEY in rows and (rows[MODEL_SLOT_KEY].window>now or getattr(rows[MODEL_SLOT_KEY],'inference_meta',{}).get('inflight',False)),'revision':rev,'policy':p,'targets':targets,'targets_active':active_targets,'budget':current_budget(),'reserved_seconds':used(GLOBAL_KEY),'cooldown_until':rows[COOLDOWN].window if COOLDOWN in rows else 0,'optional_cooldown_until':rows[OPTIONAL_COOLDOWN].window if OPTIONAL_COOLDOWN in rows else 0,'lanes':{l:{'reserved_seconds':used(GLOBAL_LANE_KEYS[l]),**{m:used('m27b-metric:'+l+':'+m) for m in METRICS}} for l in LANES}}

# Reuse the existing eight waiting-room rows and gate. No transcript or new
# broker: the metadata stores keyed account/request identities and FIFO order.
def _queue_identity(account,request_id):
    from django.conf import settings
    from .ai_quota_rules_m25b import request_hash,require_request_id
    from hashlib import sha256
    import hmac
    if not isinstance(account,str) or not account or len(account)>128:raise ValueError('Invalid queue account')
    secret=settings.SECRET_KEY
    return (hmac.new(secret.encode(),('m35a-account:'+account).encode(),sha256).hexdigest(),request_hash(secret,account,'generation',require_request_id(request_id)))


def _queue_rows():
    from .resource_admission_r119 import lock
    return [lock(QUEUE+str(i)) for i in range(8)]


def _queue_values(rows):
    return [(r.window,r.inference_meta) for r in rows]


class StudentTicket:
    def __init__(self,index,token,wait):self.index=index;self.token=token;self.wait=wait
    def _row(self,rows,now):
        row=rows[self.index]
        if row.reserved_bytes!=self.token or row.window<=now or row.inference_meta.get('state') not in ('queued','running'):raise InferenceQueueError('Inference request cancelled or expired.','inference_cancelled_or_expired')
        return row
    def check(self):
        from .models import ResourceAdmissionR119
        from django.utils import timezone
        row=ResourceAdmissionR119.objects.get(pk=QUEUE+str(self.index))
        if row.reserved_bytes!=self.token or row.window<=int(timezone.now().timestamp()) or row.inference_meta.get('state') not in ('queued','running'):raise InferenceQueueError('Inference request cancelled or expired.','inference_cancelled_or_expired')
    def ready(self):
        from django.db import transaction
        from django.utils import timezone
        from .resource_admission_r119 import lock
        from .adaptive_compute_rules_m35a import queue_head
        with transaction.atomic(durable=True):
            lock(QUEUE+'gate');rows=_queue_rows();now=int(timezone.now().timestamp());self._row(rows,now)
            return queue_head(_queue_values(rows),now)==self.index
    def running(self):
        from django.db import transaction
        from django.utils import timezone
        from .resource_admission_r119 import lock
        from .adaptive_compute_rules_m35a import queue_head
        with transaction.atomic(durable=True):
            lock(QUEUE+'gate');rows=_queue_rows();now=int(timezone.now().timestamp());row=self._row(rows,now)
            if queue_head(_queue_values(rows),now)!=self.index:raise InferenceQueueError('Inference queue order changed.')
            row.inference_meta={**row.inference_meta,'state':'running'};row.window=now+145
            row.save(update_fields=['window','inference_meta'])


@contextmanager
def student_ticket(lane,account,request_id):
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .career_ai_r139 import paid_demand
    from .adaptive_compute_rules_m35a import queue_choice
    if lane not in ('paid_academic','free_promo'):raise ValueError('Invalid student queue lane')
    identity,request=_queue_identity(account,request_id)
    permit(lane)
    if lane=='paid_academic':paid_demand()
    token=secrets.randbelow(2**63-1)+1
    with transaction.atomic(durable=True):
        gate=lock(QUEUE+'gate');rows=_queue_rows();now=int(timezone.now().timestamp());p=current()[1]
        wait=p['wait_seconds'] if lane=='paid_academic' and p['queue_limit'] else 0
        index=queue_choice(_queue_values(rows),now,p['queue_limit'] if wait else 0,identity,lane)
        if index is None:raise InferenceQueueError('Shared inference waiting room full.')
        if gate.reserved_bytes>=2**63-2:raise ValueError('Queue sequence requires review.')
        gate.reserved_bytes+=1;gate.save(update_fields=['reserved_bytes'])
        row=rows[index];row.window=now+wait+2;row.reserved_bytes=token
        row.inference_meta={'account':identity,'request':request,'lane':lane,'order':gate.reserved_bytes,'state':'queued'}
        row.save(update_fields=['window','reserved_bytes','inference_meta'])
    try:yield StudentTicket(index,token,wait)
    finally:
        with transaction.atomic(durable=True):
            lock(QUEUE+'gate');row=lock(QUEUE+str(index))
            if row.reserved_bytes==token:
                row.window=0;row.reserved_bytes=0;row.inference_meta={};row.save(update_fields=['window','reserved_bytes','inference_meta'])


def cancel_student_ticket(account,request_id):
    """Only an authenticated principal's active request, no quota refund."""
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    identity,request=_queue_identity(account,request_id)
    with transaction.atomic(durable=True):
        lock(QUEUE+'gate');rows=_queue_rows();now=int(timezone.now().timestamp())
        for row in rows:
            meta=row.inference_meta
            if row.window>now and meta.get('account')==identity and meta.get('request')==request:
                state=meta.get('state')
                if state not in ('queued','running','cancelled'):return 'not_pending'
                row.inference_meta={**meta,'state':'cancelled'};row.save(update_fields=['inference_meta'])
                return 'cancellation_requested'
    return 'not_pending'


def _activation_evidence(targets):
    """Use the existing release/model/cost review paths; no client attestations."""
    import json,hashlib
    from django.utils import timezone
    from . import release_gate056 as release
    from .model_policy_r99 import configured_policy
    from .inference_budget_r158 import _protected_adaptive_record,capacity
    from .adaptive_compute_rules_m35a import calibrated_seconds,PROFILES
    from accounts.optional_cost_r98 import require_optional_budget
    from .reuse_rules_m35b import canonical
    now=timezone.now();policy=configured_policy(now)
    if policy is None:raise ValueError('Reviewed model and release required')
    calibration,identity,host=_protected_adaptive_record(policy,now)
    if not identity or any(calibrated_seconds(k,calibration,policy,host,now) is None for k in PROFILES):
        raise ValueError('Current M47B/M47C measured acceptance required')
    capacity(policy);require_optional_budget()
    release.trusted_directory(release.APPROVAL_DIR)
    raw=release.trusted_read(release.APPROVAL_DIR/'m50c-allowance-activation.json',4096)
    def unique(pairs):
        out={}
        for k,v in pairs:
            if k in out:raise ValueError('Duplicate activation evidence key')
            out[k]=v
        return out
    record=json.loads(raw,object_pairs_hook=unique)
    validate_activation_attestation(record,commit=policy['release_commit'],target_hash=hashlib.sha256(canonical(targets)).hexdigest(),calibration_hash=identity,review_hash=policy['evidence_sha256'],now=now)
    return {'commit':policy['release_commit'],'evidence_sha256':hashlib.sha256(raw).hexdigest(),'calibration_sha256':identity}


def activate_targets(actor, expected, reason):
    """Separate fresh-MFA owner action; never called by proposal publication."""
    from django.db import transaction
    from accounts.business_m09 import owner
    from accounts.models import StudentUser
    from .resource_admission_r119 import lock
    from .models import DomainEvent
    from uuid import uuid4
    if type(expected) is not int or expected<0 or not isinstance(reason,str) or not 1<=len(reason.strip())<=240:
        raise ValueError('Explicit activation revision and reason required')
    with transaction.atomic():
        # Cost gate before capacity gate, matching existing admission lock order.
        from accounts.infra_reservation_r97 import lock_gate
        lock_gate(read_only=True)
        lock(GATE);owner(StudentUser.objects.get(pk=actor.pk))
        revision,active,targets=configuration()
        if revision!=expected:raise ValueError('Policy changed')
        evidence=_activation_evidence(targets)
        policy,limits=activated_policy(active,targets)
        return DomainEvent.objects.create(key='m27b-capacity:'+uuid4().hex,kind=POLICY,payload={'policy':policy,'targets':targets,'target_revision':TARGET_REVISION,'actor':str(actor.pk),'reason':reason.strip(),'activation':{**evidence,'limits':limits}})
