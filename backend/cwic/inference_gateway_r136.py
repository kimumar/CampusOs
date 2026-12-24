"""Single application-side inference admission foundation. No paid fallback.
M25B adds a disabled-by-default, separately budgeted Free promotional lane.
The lane is server-selected; never accept a lane from client data.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from time import monotonic
import os
import secrets
from .model_admission_r96 import is_active_fence

class AdmissionDenied(ValueError):pass
@dataclass
class _Grant:
    lane:str
    model:str
    check:object
    remaining:int
    active:bool=True
    vision_digest:str|None=None
    compute:object=None
    policy:object=None
    measured:object=None
    slot_token:object=None
    stage_plan:object=None
    maximum:int=3
    started:float=0.0
    runtime_guard:object=None
    isolation:object=None

_ACTIVE=ContextVar('cw_inference_grant_r136',default=None)
_STAGING_BENCHMARK=ContextVar('cw_staging_benchmark_r136',default=False)
_STREAM=ContextVar('cw_model_stream_r217',default=False)
# One active sequence; bounded internal prompt microbatch, not a second request.
PROMPT_BATCH=128

@contextmanager
def streaming_transport():
    if _STREAM.get():raise AdmissionDenied('Nested streaming transport')
    token=_STREAM.set(True)
    try:yield
    finally:_STREAM.reset(token)

def check_active_transport():
    grant=_ACTIVE.get()
    if grant is not None:
        if not grant.active:raise AdmissionDenied('Inactive inference reservation')
        grant.check()
        if grant.runtime_guard is None:_advance_active_hold(grant)


def _advance_active_hold(grant):
    """Advance charged compute in bounded increments. The durable master
    contingency already excludes the entire safety envelope from other users.
    Neither the student nor the client selects or sees these increments.
    """
    hold=grant.compute
    if not hold:return
    import math
    if hold.get('bounded') is True:
        guard=grant.runtime_guard
        if guard is None:raise AdmissionDenied('Contained runtime guard unavailable')
        guard.check()
        elapsed=max(1,math.ceil(monotonic()-grant.started))
        if hold['held']-elapsed<=guard.margin+2 and hold['held']<120 and not hold.get('extension_denied'):
            # The guard is never extended on a prediction alone: first commit
            # the exact increment under the existing shared budget locks.
            from .inference_budget_r158 import extend_bounded_hold,QuotaDenied
            required=min(120,max(hold['held']+5,elapsed+guard.margin+3))
            try:new=extend_bounded_hold(hold,required,grant.measured[0])
            except QuotaDenied:
                # An unavailable speculative extension must not discard work
                # that can still finish inside its already funded boundary.
                hold['extension_denied']=True
            else:
                guard.extend(new);hold['held']=new
        guard.check();return
    if hold.get('adaptive') is not True:return
    elapsed=max(1,math.ceil(monotonic()-grant.started))
    if elapsed>120:raise AdmissionDenied('Academic assistance temporarily unavailable')
    if elapsed>hold['held']:
        from .inference_budget_r158 import advance_student_hold
        hold['held']=advance_student_hold(hold,min(120,elapsed+4))
# This one existing ResourceAdmissionR119 row is a cross-process lease. For
# this key only, window stores lease expiry and reserved_bytes stores an opaque
# token; no new table, worker or persistent queue is created.
MODEL_SLOT_KEY='private-model-inference-slot-m25b'
MODEL_SLOT_LEASE_SECONDS=135


def _confirmed_stale_stop(token,now):
    """Owner-reviewed exact-token stop evidence; no automatic refund/restart."""
    try:
        import json
        from datetime import datetime,timezone
        from . import release_gate056 as release
        from .host_supervision_m17 import host_identity
        release.trusted_directory(release.APPROVAL_DIR)
        raw=release.trusted_read(release.APPROVAL_DIR/'model-stop-confirmation.json',4096)
        def unique(pairs):
            result={}
            for k,v in pairs:
                if k in result:raise ValueError('Duplicate stop evidence key')
                result[k]=v
            return result
        item=json.loads(raw,object_pairs_hook=unique)
        return (set(item)=={'schema','slot_token','host_identity','daemon_termination_verified','owner_reviewed','reviewed_at'} and type(item['schema']) is int and item['schema']==1 and type(item['slot_token']) is int and item['slot_token']==token and item['host_identity']==host_identity() and item['daemon_termination_verified'] is True and item['owner_reviewed'] is True and 0<=(datetime.fromtimestamp(now,timezone.utc)-datetime.fromisoformat(item['reviewed_at'].replace('Z','+00:00'))).total_seconds()<=3600)
    except (ValueError,TypeError,KeyError,OSError,RuntimeError,AttributeError,OverflowError):return False


def _acquire_model_slot(*,_recovered=False):
    """Acquire one expiring database lease shared by every app process/host."""
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    token=secrets.randbelow((1 << 63)-1)+1
    with transaction.atomic(durable=True):
        row=lock(MODEL_SLOT_KEY);now=int(timezone.now().timestamp())
        if 86400-now%86400<=MODEL_SLOT_LEASE_SECONDS:raise AdmissionDenied('Inference paused for UTC budget rollover. Retry shortly.')
        meta=getattr(row,'inference_meta',{})
        if meta.get('inflight') or meta.get('guard_pending'):
            if row.window>now or not _confirmed_stale_stop(row.reserved_bytes,now):
                raise AdmissionDenied('Previous model termination is unconfirmed; owner recovery required.')
        if row.window>now:
            raise AdmissionDenied('The shared local model is busy. Retry shortly.')
        recover=meta.get('adaptive') is True or meta.get('bounded') is True
        if not recover:
            row.window=now+MODEL_SLOT_LEASE_SECONDS
            row.reserved_bytes=token
            row.inference_meta={}
            row.save(update_fields=['window','reserved_bytes','inference_meta'])
    if recover:
        if _recovered:raise AdmissionDenied('Previous compute recovery requires review')
        # Never invert the existing gate -> master -> lanes -> slot order.
        # The stale row remains fenced during this separate durable transaction.
        _recover_stale_adaptive()
        return _acquire_model_slot(_recovered=True)
    return token


def _recover_stale_adaptive():
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .inference_budget_r158 import _global_state_locked,recover_adaptive_hold_locked
    with transaction.atomic(durable=True):
        master,rows,day=_global_state_locked();slot=lock(MODEL_SLOT_KEY);now=int(timezone.now().timestamp())
        meta=slot.inference_meta
        if slot.window>now:raise AdmissionDenied('The shared local model is busy. Retry shortly.')
        if meta.get('adaptive') is not True and meta.get('bounded') is not True:return
        if (meta.get('inflight') or meta.get('guard_pending')) and not _confirmed_stale_stop(slot.reserved_bytes,now):raise AdmissionDenied('Previous model termination is unconfirmed; owner recovery required.')
        recover_adaptive_hold_locked(master,rows,slot,day)


def _check_model_slot(token):
    from django.utils import timezone
    from .models import ResourceAdmissionR119
    row=ResourceAdmissionR119.objects.filter(pk=MODEL_SLOT_KEY).values('window','reserved_bytes').first()
    now=int(timezone.now().timestamp())
    if row is None or row['window']<=now or row['reserved_bytes']!=token:
        raise AdmissionDenied('The shared local model reservation expired or changed.')


def _release_model_slot(token):
    from django.db import transaction
    from .resource_admission_r119 import lock
    with transaction.atomic(durable=True):
        row=lock(MODEL_SLOT_KEY)
        if row.reserved_bytes==token and not getattr(row,'inference_meta',{}).get('inflight') and not getattr(row,'inference_meta',{}).get('adaptive') and not getattr(row,'inference_meta',{}).get('bounded') and not getattr(row,'inference_meta',{}).get('guard_pending'):
            row.window=0
            row.reserved_bytes=0
            row.inference_meta={}
            row.save(update_fields=['window','reserved_bytes','inference_meta'])


@contextmanager
def staging_benchmark_principal():
    """Capability available only to the isolated disabled synthetic benchmark command."""
    if os.environ.get('CW_ACADEMIC_LOCAL_AI_R90')!='0' or _ACTIVE.get() is not None:
        raise AdmissionDenied('Staging benchmark principal is unavailable.')
    token=_STAGING_BENCHMARK.set(True)
    try:
        yield
    finally:
        _STAGING_BENCHMARK.reset(token)


def _free_promo_enabled():
    # Separate transport-side guard; stale env flags cannot authorize Free inference.
    from .ai_quota_m25b import free_promo_runtime_enabled
    return free_promo_runtime_enabled()


def _free_promo_spare_capacity_check():
    # Student paid demand has strict priority. A Free promotional inference is
    # admitted only after 120 quiet seconds with no new paid student demand.
    from .career_ai_r139 import _quiet
    try:_quiet()
    except ValueError as exc:raise AdmissionDenied('Paid student demand has priority.') from exc


@contextmanager
def scope(lane,model,*,fence,authorize,maximum,policy=None,account=None,request_id=None,request_payload=None,vision_digest=None,stage_plan=None):
    from accounts.ai_transition_rules_r177 import require_transport
    try:require_transport()
    except ValueError as exc:raise AdmissionDenied(str(exc)) from exc
    from .model_identity_r180 import MODEL
    if model!=MODEL:raise AdmissionDenied('Only approved replacement model may receive a reservation')
    if lane not in ('paid_academic','free_promo','staging_benchmark','career_discovery','owner_optional','support_optional'):
        raise AdmissionDenied('Inference lane disabled')
    if not isinstance(model,str) or not model or not is_active_fence(fence) or not callable(authorize) or type(maximum) is not int or not 1<=maximum<=3:
        raise AdmissionDenied('Invalid inference grant')
    if _ACTIVE.get() is not None:raise AdmissionDenied('Nested inference grant')
    if stage_plan is not None:
        from .adaptive_compute_rules_m35a import validate_stage_plan
        if lane not in ('paid_academic','free_promo') or maximum!=3 or vision_digest is not None or not validate_stage_plan(stage_plan):
            raise AdmissionDenied('Invalid server inference stage plan')
    if lane=='free_promo' and not _free_promo_enabled():raise AdmissionDenied('Free promotional inference is disabled by owner policy.')
    if lane in ('paid_academic','free_promo'):
        if not isinstance(account,str) or not account:raise AdmissionDenied('Account reservation required')
        from .ai_quota_rules_m25b import require_request_id
        try:request_id=require_request_id(request_id)
        except ValueError:raise AdmissionDenied('A client idempotency key is required') from None
    optional=lane in ('owner_optional','support_optional')
    authority=None
    if optional:
        from .inference_budget_r158 import optional_authority
        authority=optional_authority(lane,account)
    measured=None
    isolation=None
    deadline=monotonic()+120
    if lane=='staging_benchmark':
        if os.environ.get('CW_ACADEMIC_LOCAL_AI_R90')!='0' or not _STAGING_BENCHMARK.get():
            raise AdmissionDenied('Only the isolated disabled staging benchmark may use this lane.')
        from .model_identity_r180 import MODEL as STAGING_MODEL
        if model!=STAGING_MODEL:
            raise AdmissionDenied('Staging benchmark model is not the pinned local model.')
    if vision_digest is not None:
        from .local_model_identity_r127 import digest
        from .vision_generation_r187 import accepted_vision
        if lane!='paid_academic' or digest(vision_digest)!=vision_digest or not accepted_vision(policy):raise AdmissionDenied('Verified Plus vision capability required')
    if lane!='staging_benchmark':
        from .inference_budget_r158 import capacity
        from .model_policy_r99 import configured_policy
        if not isinstance(policy,dict) or policy.get('model')!=model or configured_policy()!=policy:
            raise AdmissionDenied('Current accepted model policy required')
        measured=capacity(policy)
        # Only a real accepted release policy can reach production transport.
        # Synthetic/legacy fixtures are not activation evidence.
        if policy.get('release_commit'):
            from .resource_isolation_m35c import require_isolation
            isolation=require_isolation(policy)
    def check():
        if monotonic()>=deadline:raise AdmissionDenied('Inference reservation expired')
        fence()
        if isolation is not None:isolation.check()
        from .capacity_m27b import permit
        try:permit(lane)
        except ValueError as exc:raise AdmissionDenied(str(exc)) from exc
        if lane=='staging_benchmark' and (os.environ.get('CW_ACADEMIC_LOCAL_AI_R90')!='0' or not _STAGING_BENCHMARK.get()):
            raise AdmissionDenied('Staging benchmark authority changed')
        if measured is not None and (configured_policy()!=policy or capacity(policy)!=measured):
            raise AdmissionDenied('Compute authority changed')
        if lane=='career_discovery':
            from .career_ai_r139 import authorize_principal
            try:authorize_principal(model)
            except ValueError as exc:raise AdmissionDenied('Discovery principal unavailable') from exc
        if lane=='free_promo':
            if not _free_promo_enabled():raise AdmissionDenied('Free promotional inference was disabled.')
            _free_promo_spare_capacity_check()
        if optional and optional_authority(lane,account)!=authority:raise AdmissionDenied('Optional authority changed')
        if vision_digest is not None and not accepted_vision(policy):raise AdmissionDenied('Vision authority changed')
        if authorize() is not True:raise AdmissionDenied('Inference authority changed')
    check()
    # Record authenticated Plus demand before contending for the single model
    # lease. An active optional Free/discovery request observes this marker at
    # its next bounded transport check and yields; no queue is created.
    if lane=='paid_academic':
        from .career_ai_r139 import paid_demand
        paid_demand()
    slot_token=_acquire_model_slot()
    base_check=check
    def check():
        base_check()
        _check_model_slot(slot_token)
        if grant is not None and grant.runtime_guard is not None:
            grant.runtime_guard.runtime.check_authority(policy)
            _advance_active_hold(grant)
    grant=None
    active_token=None
    hold=None
    runtime=None
    runtime_guard=None
    succeeded=False
    started=monotonic()
    try:
        check()
        if measured is not None:
            from .inference_budget_r158 import reserve_global,reserve_student_inference
            if lane in ('paid_academic','free_promo'):
                if stage_plan is not None and vision_digest is None:
                    from .runtime_boundary_m35a import approved_runtime
                    runtime=approved_runtime(policy)
                hold=reserve_student_inference(account,policy,measured[0],lane,request_id,request_payload,check=check,slot_token=slot_token,maximum=maximum,vision=vision_digest is not None,stage_plan=stage_plan,**({'runtime':runtime} if runtime is not None else {}))
                if hold and hold.get('bounded'):
                    if runtime is None:raise AdmissionDenied('Missing contained runtime')
                    runtime.check_authority(policy)
                    import math
                    required=max(hold['held'],math.ceil(monotonic()-started)+runtime.margin+3)
                    if required>120:raise AdmissionDenied('Inference reservation expired before transport')
                    if required>hold['held']:
                        from .inference_budget_r158 import extend_bounded_hold
                        hold['held']=extend_bounded_hold(hold,required,measured[0])
                    runtime_guard=runtime.arm(started,hold['held'])
            elif optional:
                from .inference_budget_r158 import reserve_supervised_optional
                reserve_supervised_optional(lane,account,policy,measured,authority,slot_token,check=check)
            else:
                reserve_global(measured[0],lane=lane,check=check)
        else:
            check()
        grant=_Grant(lane,model,check,maximum,vision_digest=vision_digest,compute=hold,policy=policy,measured=measured,slot_token=slot_token,stage_plan=stage_plan,maximum=maximum,started=started,runtime_guard=runtime_guard,isolation=isolation)
        active_token=_ACTIVE.set(grant)
        try:
            yield
            check()
            succeeded=True
        finally:
            grant.active=False
            _ACTIVE.reset(active_token)
    finally:
        outcome=None
        try:
            if hold is not None:
                from .inference_budget_r158 import settle_student_hold
                if hold.get('bounded'):
                    from .inference_budget_r158 import bounded_can_finish,complete_bounded_runtime
                    if runtime_guard is not None:
                        clean=False
                        try:clean=bounded_can_finish(hold)
                        finally:outcome=runtime_guard.finish(clean)
                    else:outcome=runtime.arm_failure if runtime is not None else 'uncertain'
                    complete_bounded_runtime(hold,outcome)
                settle_student_hold(hold,policy,monotonic()-started)
                if succeeded and hold.get('bounded') and outcome!='finished':
                    raise AdmissionDenied('Academic assistance temporarily unavailable')
        finally:
            try:
                if runtime is not None:runtime.close()
            finally:_release_model_slot(slot_token)


def begin_real_transport():
    grant=_ACTIVE.get()
    if grant is None or not grant.active:raise AdmissionDenied('No active transport grant')
    grant.check()
    if grant.runtime_guard is None:_advance_active_hold(grant)
    from .inference_budget_r158 import begin_student_transport,begin_fixed_transport
    hold=grant.compute if grant.compute is not None else {'token':grant.slot_token}
    stage=(begin_student_transport(hold,grant.policy,grant.measured[0]) if grant.compute is not None else begin_fixed_transport(grant.slot_token))
    try:grant.check()
    except BaseException:
        # This boundary is before any call to HTTPConnection.request. No
        # network bytes were sent; close only this exact unsent stage.
        from .inference_budget_r158 import complete_student_transport
        complete_student_transport(hold,stage)
        raise
    return stage


def contained_transport_peer(connection):
    """Before the first POST byte, pin the actual TCP socket to our contained daemon."""
    grant=_ACTIVE.get()
    if grant is None or not grant.active or (grant.runtime_guard is None and grant.isolation is None):return
    if getattr(connection,'_tunnel_host',None):raise AdmissionDenied('Unexpected model tunnel')
    if connection.sock is None:connection.connect()
    if grant.runtime_guard is not None:grant.runtime_guard.verify_peer(connection.sock)
    if grant.isolation is not None:grant.isolation.verify_peer(connection.sock)
    grant.check()


def terminal_real_transport(stage,raw,*,stream=False):
    grant=_ACTIVE.get()
    if stage is None:return
    if grant is None or not grant.active or not isinstance(raw,dict) or raw.get('done') is not True or raw.get('model')!=grant.model:
        raise AdmissionDenied('Model termination could not be confirmed')
    from .inference_budget_r158 import complete_student_transport
    complete_student_transport(grant.compute if grant.compute is not None else {'token':grant.slot_token},stage)


# Qwen byte-level text fallback: conservatively reserve one token per UTF-8
# byte plus explicit template overhead. No approximation is used to silently
# cut instructions, JSON or source evidence. Exact runtime token accounting
# and image expansion are part of isolated native/model acceptance.
TEMPLATE_RESERVE = 128

def bound_text_context(system, prompt, options):
    if not isinstance(system, str) or not isinstance(prompt, str):
        raise AdmissionDenied('Invalid inference text')
    try:
        estimated = len(system.encode('utf-8')) + len(prompt.encode('utf-8')) + TEMPLATE_RESERVE
    except UnicodeError as exc:
        raise AdmissionDenied('Invalid inference text encoding') from exc
    if estimated + options['num_predict'] > options['num_ctx']:
        raise AdmissionDenied('Input and reserved output exceed context budget; shorten the request.')
    return estimated


def bound_payload_context(payload, policy=None):
    # One shared calculation used by preflight and the actual transport fence.
    options = dict(payload['options'])
    if isinstance(policy, dict) and 'release_commit' in policy:
        options['num_ctx'] = min(options['num_ctx'], policy['context_tokens'])
        options['num_predict'] = min(options['num_predict'], policy['normal_tokens'])
    bound_text_context(payload['system'], payload['prompt'], options)
    return options


def authorize_transport(method,path,body):
    """Verify every real POST, including moderation, before bytes leave process."""
    from accounts.ai_transition_rules_r177 import require_transport
    try:policy=require_transport()
    except ValueError as exc:raise AdmissionDenied(str(exc)) from exc
    import json
    if method!='POST' or path!='/api/generate':raise AdmissionDenied('Unapproved model transport')
    grant=_ACTIVE.get()
    if grant is None or not grant.active or grant.remaining<1:raise AdmissionDenied('No active inference reservation')
    if not isinstance(body,(str,bytes)) or len(body)>65536:raise AdmissionDenied('Model payload outside bound')
    try:payload=json.loads(body)
    except (TypeError,ValueError):raise AdmissionDenied('Invalid model payload') from None
    if not isinstance(payload,dict) or payload.get('model')!=grant.model or type(payload.get('stream')) is not bool:raise AdmissionDenied('Model request outside grant')
    if payload['stream'] and (not _STREAM.get() or grant.lane not in ('paid_academic','free_promo','staging_benchmark') or 'images' in payload):raise AdmissionDenied('Unapproved streaming transport')
    from .model_identity_r180 import MODEL
    if grant.model!=MODEL or payload.get('think') is not False:raise AdmissionDenied('Only approved non-thinking replacement transport')
    options=payload.get('options')
    allowed={'model','system','prompt','stream','format','keep_alive','options','think'}
    if 'images' in payload:
        if grant.vision_digest is None or grant.lane!='paid_academic':raise AdmissionDenied('No image inference grant')
        from .vision_rules_r187 import bound_transport
        try:bound_transport(payload,grant.vision_digest)
        except ValueError as exc:raise AdmissionDenied(str(exc)) from exc
        allowed.add('images')
    if set(payload)!=allowed or payload['format']!='json' or payload['keep_alive'] not in ('30s','1m') or not isinstance(payload['system'],str) or not 1<=len(payload['system'])<=4096 or not isinstance(payload['prompt'],str) or not 1<=len(payload['prompt'])<=10000 or not isinstance(options,dict) or set(options)!={'num_ctx','num_predict','temperature'} or type(options['num_ctx']) is not int or not 1<=options['num_ctx']<=4096 or type(options['num_predict']) is not int or not 1<=options['num_predict']<=450 or type(options['temperature']) not in (int,float) or not 0<=options['temperature']<=0.2:
        raise AdmissionDenied('Model context or output outside reservation')
    if isinstance(policy,dict) and "release_commit" in policy:
        if "images" in payload and not policy.get("image_understanding_enabled"):raise AdmissionDenied("Image understanding disabled")
    payload['options']=bound_payload_context(payload,policy)
    if grant.stage_plan is not None:
        # Only the server-prepared three-stage plan is accepted. The actual
        # transport cannot expand a preflighted input/output ceiling.
        from .adaptive_compute_rules_m35a import validate_stage_plan
        if not validate_stage_plan(grant.stage_plan) or grant.maximum!=3:
            raise AdmissionDenied('Invalid server inference stage plan')
        _,input_cap,output_cap=grant.stage_plan[grant.maximum-grant.remaining]
        actual=bound_text_context(payload['system'],payload['prompt'],payload['options'])
        if actual>input_cap or payload['options']['num_predict']>output_cap:
            raise AdmissionDenied('Inference stage exceeded preflighted context')
    # Server-owned runtime setting; callers cannot inject or increase it.
    if grant.lane in ('paid_academic','free_promo','staging_benchmark'):
        payload['options']['num_batch']=min(PROMPT_BATCH,payload['options']['num_ctx'])
    body=json.dumps(payload,separators=(',',':')).encode()
    grant.check()
    grant.remaining-=1
    return body
