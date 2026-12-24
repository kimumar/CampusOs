"""Measured, durable shared inference budget with M25B lane allocations.
Reservations cover the full workflow, moderation, retries and failures. No refunds,
paid fallback or unmeasured capacity. Student core+generation quotas, rolling
rate guard and global lane capacity are reserved atomically before model transport.
"""
import os
from pathlib import Path
from .career_ai_rules_r139 import safe_daily_seconds, RESERVE_SECONDS
from .resource_admission_rules_r119 import next_reservation
from .ai_quota_rules_m25b import lane_allocation, validate_global_lane_state

GLOBAL_KEY='private-model-compute-r158'
GLOBAL_LANE_KEYS={
    'paid_academic':'private-model-compute-r158:paid',
    'free_promo':'private-model-compute-r158:free-promo',
    'career_discovery':'private-model-compute-r158:discovery',
}

class QuotaDenied(ValueError):
    def __init__(self,retry):
        super().__init__('Campus AI request limit reached. Please try again later.')
        self.retry=max(1,int(retry))


def capacity(policy):
    from django.utils import timezone
    from .model_policy_r99 import activation_directory
    from .local_model_identity_r127 import read_json
    filename=os.environ.get('CW_MODEL_COMPUTE_ACCEPTANCE_R158') or os.environ.get('CW_CAREER_AI_ACCEPTANCE_R139')
    if not filename:raise ValueError('Measured shared compute acceptance required')
    path=Path(filename);activation_directory(path.parent)
    if not path.is_file() or path.is_symlink():raise ValueError('Protected compute evidence required')
    record,identity=read_json(path,4096)
    from .capacity_m27b import checked_capacity
    safe,revision=checked_capacity(safe_daily_seconds(record,policy,timezone.now()))
    if safe<RESERVE_SECONDS:raise ValueError('Owner compute capacity unavailable')
    return safe,(identity,revision)


def reserve_account(account,policy,*,nested=False):
    """Retain the pre-M25B rolling rate guard; caller may wrap it atomically."""
    from django.db import transaction
    from django.utils import timezone
    from accounts.throttle_store_r95 import reserve_sliding
    if not nested and not transaction.get_autocommit():raise ValueError('Account reservation must commit before inference')
    if not isinstance(account,str) or not account or len(account)>128:raise ValueError('Invalid account')
    now=timezone.now().timestamp()
    for period,limit in ((60,policy['per_minute']),(86400,policy['per_day'])):
        accepted,_,retry=reserve_sliding('private-generation:'+account,now,period,limit)
        if not accepted:raise QuotaDenied(retry)


def _current(row,day):
    return row.reserved_bytes if row.window==day else 0


def _validated_usage(master, rows, day):
    if (type(master.window) is not int or not 0 <= master.window <= day or
            type(master.reserved_bytes) is not int or master.reserved_bytes < 0):
        raise ValueError('Shared inference master state requires review.')
    used=validate_global_lane_state({name:(row.window,row.reserved_bytes) for name,row in rows.items()},day)
    master_used=_current(master,day)
    if sum(used.values()) > master_used:
        raise ValueError('Shared inference master under-reports lane reservations.')
    return used,master_used


def _global_state_locked():
    """Existing policy gate, master, then all lanes; clock AFTER lock waits."""
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .capacity_m27b import GATE
    lock(GATE)
    master=lock(GLOBAL_KEY)
    rows={name:lock(key) for name,key in GLOBAL_LANE_KEYS.items()}
    return master,rows,int(timezone.now().timestamp())//86400


def _contingency(master,day):
    """One durable contingent headroom claim, bound to the existing model lease.

    It is unavailable to *every* other writer, not a second balance or queue.
    A previous UTC window must be recovered before another reservation.
    """
    meta=getattr(master,'inference_meta',{})
    if meta=={}:return None
    if (not isinstance(meta,dict) or set(meta) not in ({'token','day','lane','remaining'},{'token','day','lane','remaining','bounded'})
            or type(meta['token']) is not int or meta['token']<=0
            or type(meta['day']) is not int or meta['day']!=day
            or meta['lane'] not in ('paid_academic','free_promo')
            or type(meta['remaining']) is not int or not 0<=meta['remaining']<RESERVE_SECONDS
            or ('bounded' in meta and (meta['bounded'] is not True or meta['remaining']!=0))):
        raise ValueError('Shared inference contingency requires recovery')
    return meta


def _effective_usage(master,rows,day):
    used,total=_validated_usage(master,rows,day)
    pending=_contingency(master,day)
    if pending:
        used[pending['lane']]+=pending['remaining'];total+=pending['remaining']
    return used,total


def _write_global_locked(safe,lane,master,rows,day,amount=RESERVE_SECONDS,*,bound_token=None):
    from django.utils import timezone
    from .capacity_rules_m27b import reserve_lanes
    pending=_contingency(master,day)
    if pending and pending.get('bounded') and (bound_token!=pending['token'] or lane!=pending['lane']):
        raise ValueError('Existing contained workflow must settle first')
    used,master_used=_effective_usage(master,rows,day)
    if sum(used.values()) > safe:
        raise ValueError('Shared inference lane total exceeds reviewed capacity.')
    outcome=reserve_lanes(safe,used,master_used,lane,amount)
    if outcome is None:
        seconds=int(timezone.now().timestamp())
        raise QuotaDenied(max(1,86400-(seconds%86400)))
    # Admission sees the protected headroom; actual booked usage does not
    # double count it. Both rows are locked in the established order.
    booked,booked_total=_validated_usage(master,rows,day)
    lane_row=rows[lane]
    lane_row.reserved_bytes=booked[lane]+amount
    lane_row.window=day
    lane_row.save(update_fields=['window','reserved_bytes'])
    master.reserved_bytes=booked_total+amount
    master.window=day
    master.save(update_fields=['window','reserved_bytes'])


def _reserve_global_locked(safe,lane):
    if lane not in GLOBAL_LANE_KEYS:raise ValueError('Unknown global inference lane')
    master,rows,day=_global_state_locked()
    _write_global_locked(safe,lane,master,rows,day)


def residual_status(safe, *, records=None, day=None):
    """Advisory snapshot only; final reservation still uses durable row locks."""
    from django.utils import timezone
    from .ai_quota_rules_m25b import lane_allocation
    from .optional_shared_rules_r182 import released_seconds
    from types import SimpleNamespace
    if records is None:
        from .models import ResourceAdmissionR119
        records={r.key:r for r in ResourceAdmissionR119.objects.filter(key__in=[GLOBAL_KEY,*GLOBAL_LANE_KEYS.values()])}
    if day is None:day=int(timezone.now().timestamp())//86400
    empty=SimpleNamespace(window=0,reserved_bytes=0)
    used,master=_effective_usage(records.get(GLOBAL_KEY,empty),{l:records.get(k,empty) for l,k in GLOBAL_LANE_KEYS.items()},day)
    cap=lane_allocation(safe,'free_promo')
    # A reduced owner ceiling can legitimately be below already spent seconds.
    # Do not erase usage; report no capacity until the window resets or limits permit.
    remaining=0 if master>safe else released_seconds(safe,used,master)
    return {'effective_daily_seconds':safe,'residual_max_seconds':cap,'residual_used_seconds':used['free_promo'],'residual_remaining_seconds':remaining,'total_reserved_seconds':master}


def reserve_global(safe,lane='paid_academic',*,nested=False,check=None):
    from django.db import transaction
    from .career_ai_r139 import free_promo_priority_locked
    if not nested and not transaction.get_autocommit():raise ValueError('Global reservation must commit before inference')
    def reserve():
        if lane=='career_discovery':
            free_promo_priority_locked()
        _reserve_global_locked(safe,lane)
        if check is not None:check()
    if nested:
        reserve()
        return
    with transaction.atomic(durable=True):
        reserve()


def reserve_student_inference(account,policy,safe,lane,request_id,request_payload=None,*,check=None,slot_token=None,maximum=3,vision=False,stage_plan=None,runtime=None):
    """Atomically reserve core+generation quota, rate guard and shared compute."""
    from django.db import transaction
    from django.utils import timezone
    from accounts.models import StudentUser
    from accounts.throttle_store_r95 import reserve_sliding
    from .ai_quota_m25b import reserve_core_locked,reserve_generation_locked
    from .career_ai_r139 import free_promo_priority_locked,paid_demand_locked
    if not transaction.get_autocommit():raise ValueError('Inference reservation must start from autocommit')
    if lane not in ('paid_academic','free_promo') or not isinstance(account,str) or not account:
        raise ValueError('Invalid student inference reservation')
    with transaction.atomic(durable=True):
        user=StudentUser.objects.select_for_update().get(pk=account,is_active=True,email_verified=True,is_staff=False,is_superuser=False)
        # The core and generation legs share the timestamp after the account lock.
        now=timezone.now()
        reserve_core_locked(user,request_id,now,request_payload)
        reserve_generation_locked(user,lane,request_id,now,request_payload)
        for period,limit in ((60,policy['per_minute']),(86400,policy['per_day'])):
            accepted,_,retry=reserve_sliding('private-generation:'+account,now.timestamp(),period,limit)
            if not accepted:raise QuotaDenied(retry)
        # Global lock order is account row -> paid-demand marker -> policy gate -> master -> lanes.
        # Plus and Free therefore cannot deadlock by acquiring the shared marker/global locks in reverse order.
        if lane=='free_promo':
            free_promo_priority_locked(now)
        else:
            paid_demand_locked(now)
        if slot_token is None:
            _reserve_global_locked(safe,lane)
            if check is not None:check()
            return None
        # All real student workflows bind their hold to the existing model lease.
        # A single UTC window funds the full maximum workflow; never reset a live hold.
        from .inference_gateway_r136 import MODEL_SLOT_KEY,MODEL_SLOT_LEASE_SECONDS
        from .resource_admission_r119 import lock
        master,rows,day=_global_state_locked()
        slot=lock(MODEL_SLOT_KEY);now=timezone.now()
        timestamp=int(now.timestamp())
        if timestamp//86400!=day or 86400-timestamp%86400<=MODEL_SLOT_LEASE_SECONDS:
            raise QuotaDenied(max(1,86400-timestamp%86400))
        if slot.reserved_bytes!=slot_token or slot.window<=timestamp or slot.inference_meta:
            raise ValueError('Inference lease changed before compute reservation')
        profile,evidence=adaptive_profile(policy,stage_plan,maximum,vision=vision,now=now)
        return _open_student_hold_locked(master,rows,slot,day,safe,lane,slot_token,profile,evidence,check=check,runtime=runtime)


def _open_student_hold_locked(master,rows,slot,day,safe,lane,token,profile,evidence,*,check=None,runtime=None):
    """Bind compute and one runtime lease. Accepted kernel containment allows
    a genuinely smaller hold; otherwise retain the R220 full safety envelope.
    Calibration alone never authorizes a smaller physical runtime deadline.
    """
    from .capacity_rules_m27b import reserve_lanes
    if _contingency(master,day) is not None:raise ValueError('Previous adaptive reservation requires recovery')
    held=profile if evidence is not None and type(profile) is int and 1<=profile<RESERVE_SECONDS else RESERVE_SECONDS
    # Smaller genuinely admitted amounts require an owner-reviewed kernel
    # containment capability, not merely an accepted estimate.
    bounded=runtime is not None and runtime.matches(evidence,held)
    used,total=_validated_usage(master,rows,day)
    if reserve_lanes(safe,used,total,lane,held if bounded else RESERVE_SECONDS) is None:
        from django.utils import timezone
        raise QuotaDenied(max(1,86400-int(timezone.now().timestamp())%86400))
    _write_global_locked(safe,lane,master,rows,day,held)
    if bounded:
        master.inference_meta={'token':token,'day':day,'lane':lane,'remaining':0,'bounded':True}
        master.save(update_fields=['inference_meta'])
    elif held<RESERVE_SECONDS:
        master.inference_meta={'token':token,'day':day,'lane':lane,'remaining':RESERVE_SECONDS-held}
        master.save(update_fields=['inference_meta'])
    slot.inference_meta={'day':day,'lane':lane,'held':held,'profile':profile,'evidence':evidence,'inflight':False,'attempts':0,'completed':0,'settled':False,'adaptive':held<RESERVE_SECONDS and not bounded}
    if bounded:slot.inference_meta.update(bounded=True,guard_pending=True,runtime_id=runtime.identity)
    slot.save(update_fields=['inference_meta'])
    if check is not None:check()
    return {'token':token,'held':held,'evidence':evidence,'adaptive':held<RESERVE_SECONDS and not bounded,**({'bounded':True,'runtime_id':runtime.identity} if bounded else {})}


def _convert_contingency_locked(master,rows,slot,day,required):
    """Convert already-protected headroom into charged seconds, atomically.
    This is settlement of existing authority, not a fresh admission, even if
    the owner has since reduced the capacity ceiling. No quota is refunded.
    """
    from .adaptive_compute_rules_m35a import extension_amount
    meta=slot.inference_meta;pending=_contingency(master,day)
    if (pending is None or pending['token']!=slot.reserved_bytes or pending['lane']!=meta.get('lane')
            or meta.get('day')!=day or pending['remaining']+meta.get('held',0)!=RESERVE_SECONDS
            or meta.get('adaptive') is not True or meta.get('settled')):
        raise ValueError('Adaptive compute headroom mismatch')
    delta=extension_amount(meta['held'],required)
    if delta:
        used,total=_validated_usage(master,rows,day);row=rows[meta['lane']]
        master.reserved_bytes=total+delta;row.reserved_bytes=used[meta['lane']]+delta
        master.inference_meta={**pending,'remaining':pending['remaining']-delta}
        master.save(update_fields=['reserved_bytes','inference_meta']);row.save(update_fields=['reserved_bytes'])
        slot.inference_meta={**meta,'held':meta['held']+delta};slot.save(update_fields=['inference_meta'])
    return slot.inference_meta['held']


def advance_student_hold(hold,required):
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .inference_gateway_r136 import MODEL_SLOT_KEY
    with transaction.atomic(durable=True):
        master,rows,day=_global_state_locked();slot=lock(MODEL_SLOT_KEY)
        if slot.reserved_bytes!=hold['token'] or slot.window<=int(timezone.now().timestamp()):raise ValueError('Adaptive inference lease expired')
        return _convert_contingency_locked(master,rows,slot,day,required)


def _bounded_state(master,slot,day,hold):
    meta=slot.inference_meta;pending=_contingency(master,day)
    if (slot.reserved_bytes!=hold['token'] or meta.get('bounded') is not True or
            meta.get('runtime_id')!=hold.get('runtime_id') or meta.get('day')!=day or master.window!=day or
            not pending or pending.get('bounded') is not True or pending['token']!=hold['token'] or pending['lane']!=meta.get('lane')):
        raise ValueError('Contained workflow identity changed')
    return meta


def extend_bounded_hold(hold,required,safe):
    """Commit only the increment before the independent guard can extend its deadline."""
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .inference_gateway_r136 import MODEL_SLOT_KEY
    from .adaptive_compute_rules_m35a import extension_amount
    with transaction.atomic(durable=True):
        master,rows,day=_global_state_locked();slot=lock(MODEL_SLOT_KEY)
        meta=_bounded_state(master,slot,day,hold)
        if slot.window<=int(timezone.now().timestamp()) or meta.get('settled') or not meta.get('guard_pending'):
            raise ValueError('Contained inference authority expired')
        delta=extension_amount(meta['held'],required)
        if delta:
            _write_global_locked(safe,meta['lane'],master,rows,day,delta,bound_token=hold['token'])
            slot.inference_meta={**meta,'held':meta['held']+delta};slot.save(update_fields=['inference_meta'])
        return slot.inference_meta['held']


def bounded_can_finish(hold):
    """Never disarm a watchdog when a durable POST is unresolved."""
    from django.db import transaction
    from .resource_admission_r119 import lock
    from .inference_gateway_r136 import MODEL_SLOT_KEY
    with transaction.atomic(durable=True):
        slot=lock(MODEL_SLOT_KEY);meta=slot.inference_meta
        return (slot.reserved_bytes==hold['token'] and meta.get('runtime_id')==hold.get('runtime_id') and
                meta.get('guard_pending') is True and not meta.get('inflight') and meta.get('attempts')==meta.get('completed'))


def complete_bounded_runtime(hold,outcome):
    """Called only by the gateway with the private guard's finalized outcome.
    A kernel-empty process tree can complete an unresolved stage, but cannot
    publish its draft. Uncertain results deliberately retain the durable fence.
    """
    from django.db import transaction
    from .resource_admission_r119 import lock
    from .inference_gateway_r136 import MODEL_SLOT_KEY
    if outcome not in ('finished','stopped','uncertain','unstarted'):raise ValueError('Invalid runtime outcome')
    with transaction.atomic(durable=True):
        slot=lock(MODEL_SLOT_KEY);meta=slot.inference_meta
        if slot.reserved_bytes!=hold['token'] or meta.get('runtime_id')!=hold.get('runtime_id') or meta.get('guard_pending') is not True:
            raise ValueError('Stale contained runtime receipt')
        if outcome=='uncertain':return
        if outcome=='finished' and (meta.get('inflight') or meta.get('attempts')!=meta.get('completed')):
            raise ValueError('Outstanding transport cannot disarm runtime guard')
        if outcome=='unstarted' and (meta.get('inflight') or meta.get('attempts')!=0):raise ValueError('Runtime already started')
        slot.inference_meta={**meta,'guard_pending':False,'runtime_outcome':outcome,'inflight':False,'completed':meta['attempts']}
        slot.save(update_fields=['inference_meta'])


def _charge_bounded_locked(master,rows,slot,day,required):
    """Conservative overrun/unknown accounting; never erase consumed compute."""
    meta=slot.inference_meta;used,total=_validated_usage(master,rows,day)
    delta=max(0,required-meta['held'])
    if delta:
        lane=rows[meta['lane']];lane.reserved_bytes=used[meta['lane']]+delta
        master.reserved_bytes=total+delta
        lane.save(update_fields=['reserved_bytes']);master.save(update_fields=['reserved_bytes'])
        slot.inference_meta={**meta,'held':meta['held']+delta};slot.save(update_fields=['inference_meta'])
    return slot.inference_meta


def _settle_bounded_locked(master,rows,slot,day,hold,elapsed,evidence_current,identity,now):
    import math
    from .adaptive_compute_rules_m35a import settlement_delta
    meta=slot.inference_meta;old_day=meta['day']
    _bounded_state(master,slot,old_day,hold)
    confirmed=(not meta.get('guard_pending') and not meta.get('inflight') and meta.get('attempts')==meta.get('completed'))
    measured=type(elapsed) in (int,float) and math.isfinite(elapsed) and elapsed>=0
    actual=max(1,math.ceil(elapsed)) if measured else RESERVE_SECONDS
    valid=(confirmed and measured and evidence_current and meta.get('evidence')==identity and day==old_day and
           slot.window>int(now.timestamp()) and meta.get('runtime_outcome') in ('finished','stopped'))
    # An overrun, uncertain stop or stale evidence conservatively consumes
    # the fallback (or more if observed). No smaller reservation is invented
    # on an unverified failure and no account entitlement is refunded.
    required=actual if valid and actual<=meta['held'] else max(RESERVE_SECONDS,actual)
    meta=_charge_bounded_locked(master,rows,slot,old_day,required)
    delta=settlement_delta(min(meta['held'],RESERVE_SECONDS),elapsed,confirmed=valid and required==actual,day=old_day,current_day=day) if meta['held']<=RESERVE_SECONDS else 0
    if delta:
        used,total=_validated_usage(master,rows,old_day);row=rows[meta['lane']]
        if used[meta['lane']]<delta or total<delta:raise ValueError('Contained settlement requires review')
        row.reserved_bytes-=delta;master.reserved_bytes-=delta
        row.save(update_fields=['reserved_bytes']);master.save(update_fields=['reserved_bytes'])
    if confirmed:
        master.inference_meta={};master.save(update_fields=['inference_meta'])
    slot.inference_meta={**meta,'settled':True,'released':delta,'bounded':not confirmed};slot.save(update_fields=['inference_meta'])
    return delta


def _protected_adaptive_record(policy,now):
    if not isinstance(policy,dict) or not policy.get('release_commit'):return None,None,None
    try:
        import json,hashlib
        from . import release_gate056 as release
        from .host_supervision_m17 import host_identity
        release.trusted_directory(release.APPROVAL_DIR)
        raw=release.trusted_read(release.APPROVAL_DIR/'model-adaptive-compute.json',4096)
        def unique(pairs):
            out={}
            for k,v in pairs:
                if k in out:raise ValueError('Duplicate evidence key')
                out[k]=v
            return out
        return json.loads(raw,object_pairs_hook=unique),hashlib.sha256(raw).hexdigest(),host_identity()
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):return None,None,None


def adaptive_profile(policy,payload,maximum,*,vision=False,now):
    from .adaptive_compute_rules_m35a import calibrated_seconds,classify_stages,FALLBACK
    record,identity,host=_protected_adaptive_record(policy,now)
    profile=classify_stages(payload,vision=vision or maximum!=3)
    seconds=calibrated_seconds(profile,record,policy,host,now)
    if seconds is not None and seconds<FALLBACK:
        from .capacity_m27b import profile_seconds
        seconds=profile_seconds(profile,seconds)
    # Invalid evidence disables reconciliation. Valid evidence, including a
    # reviewed 120s profile, permits only confirmed terminal reconciliation.
    return (FALLBACK,None) if seconds is None else (seconds,identity)


def begin_student_transport(hold,policy,safe):
    """Atomically extend the existing hold BEFORE a POST, never refund on timeout.

    Until real runtime-enforced stage bounds are accepted, a transport can
    consume the full remaining workflow ceiling (including uncertain stop).
    Fund that ceiling rather than silently shorten the model's answer timeout.
    """
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .inference_gateway_r136 import MODEL_SLOT_KEY
    from .adaptive_compute_rules_m35a import extension_amount,FALLBACK
    with transaction.atomic(durable=True):
        master,rows,day=_global_state_locked();slot=lock(MODEL_SLOT_KEY);now=int(timezone.now().timestamp())
        meta=slot.inference_meta
        if slot.reserved_bytes!=hold['token'] or slot.window<=now or meta.get('day')!=day or meta.get('settled') or meta.get('inflight') or meta.get('attempts')!=meta.get('completed'):
            raise ValueError('Inference hold no longer authorizes transport')
        if meta.get('bounded') is True:
            _bounded_state(master,slot,day,hold)
            if not meta.get('guard_pending'):raise ValueError('Contained runtime guard inactive')
            delta=0
        elif meta.get('adaptive') is True:
            # Validate the protected contingency before each POST. The grant
            # advances booked seconds as observed elapsed time crosses the
            # profile, without shortening the permitted answer on that basis.
            _convert_contingency_locked(master,rows,slot,day,meta['held'])
            delta=0
        else:
            delta=extension_amount(meta['held'],FALLBACK)
            if delta:_write_global_locked(safe,meta['lane'],master,rows,day,delta)
        meta={**meta,'held':meta['held']+delta,'inflight':True,'attempts':meta['attempts']+1}
        slot.inference_meta=meta;slot.save(update_fields=['inference_meta'])
        return meta['attempts']



def begin_fixed_transport(token):
    """Fence every fixed-budget consumer, including optional and benchmark.
    Fixed lane compute was already reserved (benchmark is isolated).
    Never allow another POST on an uncertain transport or expired UTC window.
    """
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .inference_gateway_r136 import MODEL_SLOT_KEY
    with transaction.atomic(durable=True):
        slot=lock(MODEL_SLOT_KEY);now=int(timezone.now().timestamp());day=now//86400
        meta=slot.inference_meta
        if slot.reserved_bytes!=token or slot.window<=now or slot.window//86400!=day:
            raise ValueError('Fixed inference lease no longer authorizes transport')
        if not meta:meta={'day':day,'fixed':True,'inflight':False,'attempts':0,'completed':0}
        if meta.get('fixed') is not True or meta.get('day')!=day or meta.get('inflight') or meta.get('attempts')!=meta.get('completed') or meta.get('attempts',3)>=3:
            raise ValueError('Previous fixed inference termination unconfirmed')
        slot.inference_meta={**meta,'inflight':True,'attempts':meta['attempts']+1}
        slot.save(update_fields=['inference_meta'])
        return slot.inference_meta['attempts']

def complete_student_transport(hold,stage):
    """Only called after a complete terminal response from the real loopback runtime."""
    from django.db import transaction
    from .resource_admission_r119 import lock
    from .inference_gateway_r136 import MODEL_SLOT_KEY
    with transaction.atomic(durable=True):
        slot=lock(MODEL_SLOT_KEY);meta=slot.inference_meta
        if slot.reserved_bytes!=hold['token'] or not meta.get('inflight') or meta.get('attempts')!=stage or meta.get('completed')!=stage-1:
            raise ValueError('Stale or duplicate model terminal receipt')
        slot.inference_meta={**meta,'inflight':False,'completed':stage};slot.save(update_fields=['inference_meta'])


def settle_student_hold(hold,policy,elapsed):
    """Exactly-once settlement on the fenced slot; quotas are never modified."""
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .inference_gateway_r136 import MODEL_SLOT_KEY
    from .adaptive_compute_rules_m35a import settlement_delta
    now=timezone.now();record,identity,host=_protected_adaptive_record(policy,now)
    from .adaptive_compute_rules_m35a import calibrated_seconds,PROFILES
    evidence_current=hold['evidence'] is not None and identity==hold['evidence'] and all(calibrated_seconds(p,record,policy,host,now) is not None for p in PROFILES)
    if hold.get('bounded') and evidence_current:
        from .runtime_boundary_m35a import runtime_review_current
        evidence_current=runtime_review_current(policy,hold['runtime_id'],identity,now)
    with transaction.atomic(durable=True):
        master,rows,day=_global_state_locked();slot=lock(MODEL_SLOT_KEY);meta=slot.inference_meta
        if slot.reserved_bytes!=hold['token'] or meta.get('settled'):return 0
        pending=_contingency(master,meta.get('day',day))
        if meta.get('bounded') is True:
            return _settle_bounded_locked(master,rows,slot,day,hold,elapsed,evidence_current,identity,now)
        if meta.get('adaptive') is True:
            # If a cancellation or failed transport has uncertain termination,
            # convert ALL contingent headroom to charged compute. Keep the
            # transport fence; even stale/next-day recovery cannot refund it.
            if pending is None or pending['token']!=hold['token']:raise ValueError('Missing adaptive contingency')
            confirmed=(not meta.get('inflight') and meta.get('attempts')==meta.get('completed'))
            valid=(confirmed and day==meta['day'] and slot.window>int(timezone.now().timestamp())
                   and evidence_current and meta.get('evidence')==identity)
            import math
            actual=max(1,math.ceil(elapsed)) if type(elapsed) in (int,float) and math.isfinite(elapsed) and elapsed>=0 else RESERVE_SECONDS
            required=min(RESERVE_SECONDS,actual) if valid else RESERVE_SECONDS
            _convert_contingency_locked(master,rows,slot,meta['day'],required)
            meta=slot.inference_meta;pending=_contingency(master,meta['day'])
            # If actual occupancy exceeded the 120s envelope, charge the
            # demonstrably consumed seconds rather than treating them as free.
            # This may exceed policy capacity; subsequent admission fails shut.
            if actual>RESERVE_SECONDS:
                extra=actual-RESERVE_SECONDS;row=rows[meta['lane']]
                row.reserved_bytes+=extra;master.reserved_bytes+=extra
                row.save(update_fields=['reserved_bytes']);master.save(update_fields=['reserved_bytes'])
            delta=settlement_delta(meta['held'],elapsed,confirmed=valid,day=meta['day'],current_day=day)
            if delta:
                used,total=_validated_usage(master,rows,day);row=rows[meta['lane']]
                if used[meta['lane']]<delta or total<delta:raise ValueError('Compute settlement requires ledger review')
                row.reserved_bytes-=delta;master.reserved_bytes-=delta
                row.save(update_fields=['reserved_bytes']);master.save(update_fields=['reserved_bytes'])
            released=delta+pending['remaining']
            master.inference_meta={};master.save(update_fields=['inference_meta'])
            # Mark financial settlement separately from physical termination.
            # An uncertain transport remains fenced, even when charged.
            slot.inference_meta={**meta,'settled':True,'released':released,'adaptive':False}
            slot.save(update_fields=['inference_meta']);return released
        if slot.window<=int(timezone.now().timestamp()) or meta.get('inflight') or meta.get('attempts')!=meta.get('completed'):return 0
        import math
        if meta['day']==day and type(elapsed) in (int,float) and math.isfinite(elapsed) and elapsed>RESERVE_SECONDS:
            extra=math.ceil(elapsed)-RESERVE_SECONDS;row=rows[meta['lane']]
            _validated_usage(master,rows,day)
            row.reserved_bytes+=extra;master.reserved_bytes+=extra
            row.save(update_fields=['reserved_bytes']);master.save(update_fields=['reserved_bytes'])
        delta=settlement_delta(meta['held'],elapsed,confirmed=evidence_current and meta['evidence']==identity,day=meta['day'],current_day=day)
        if delta:
            used,total=_validated_usage(master,rows,day);lane=meta['lane'];row=rows[lane]
            if used[lane]<delta or total<delta:raise ValueError('Compute settlement requires ledger review')
            row.reserved_bytes-=delta;master.reserved_bytes-=delta
            row.save(update_fields=['reserved_bytes']);master.save(update_fields=['reserved_bytes'])
        slot.inference_meta={**meta,'settled':True,'released':delta};slot.save(update_fields=['inference_meta'])
        return delta


def recover_adaptive_hold_locked(master,rows,slot,day):
    """Called only after the exact stale lease is safe to recover; retain full
    charge, even if it was an unstarted request or the UTC day has rolled.
    The previous day's ledger has not been reset while contingency exists.
    """
    meta=slot.inference_meta;old_day=meta.get('day')
    pending=_contingency(master,old_day)
    if (pending is None or pending['token']!=slot.reserved_bytes or old_day>day
            or master.window!=old_day or rows[meta['lane']].window!=old_day):
        raise ValueError('Stale adaptive compute requires owner review')
    if meta.get('bounded') is True:
        _bounded_state(master,slot,old_day,{'token':slot.reserved_bytes,'runtime_id':meta.get('runtime_id')})
        _charge_bounded_locked(master,rows,slot,old_day,RESERVE_SECONDS)
    else:_convert_contingency_locked(master,rows,slot,old_day,RESERVE_SECONDS)
    master.inference_meta={};master.save(update_fields=['inference_meta'])
    slot.inference_meta={**slot.inference_meta,'adaptive':False,'bounded':False,'guard_pending':False,'settled':True,'released':0}
    slot.save(update_fields=['inference_meta'])


OPTIONAL_METERS={'owner_optional':'r179-owner-inference','support_optional':'r179-support-inference'}

def optional_authority(lane,account):
    from accounts.ai_transition_rules_r177 import require_transport
    require_transport()
    from accounts.models import StudentUser
    from accounts.supervision_r179 import current
    from accounts.ai_transition_r177 import current as ai_current
    from accounts.supervision_rules_r179 import budget_status
    from accounts.infra_budget_r96 import current_budget
    from .capacity_m27b import current as capacity_current,health_check
    from .career_ai_r139 import _quiet
    if lane not in OPTIONAL_METERS or not isinstance(account,str) or not account or len(account)>128:raise ValueError('Invalid optional principal')
    actor=StudentUser.objects.filter(pk=account,is_active=True,email_verified=True).first()
    if actor is None or (lane=='owner_optional' and not (actor.is_staff and actor.is_superuser)) or (lane=='support_optional' and (actor.is_staff or actor.is_superuser)):raise ValueError('Optional principal unavailable')
    rev,p=current();ar,ai=ai_current();cr,cp=capacity_current()
    enabled='owner_optional_generation' if lane=='owner_optional' else 'optional_generation'
    limit='owner_daily_optional_seconds' if lane=='owner_optional' else 'daily_optional_seconds'
    # The restored Free tasting and optional owner/support uses share one
    # residual lane. Capacity is released only under the durable global lock
    # below, after the paid-demand and queue checks, never from paid/discovery.
    if not ai['generation_enabled'] or not p[enabled] or p[limit]<RESERVE_SECONDS:raise ValueError('Optional release unavailable')
    if budget_status(current_budget(),ai['budget_warning_pct'],ai['budget_critical_pct'])!='within':raise ValueError('Optional budget pressure')
    health_check(lane);_quiet()
    return (rev,ar,cr,p[limit])

def reserve_supervised_optional(lane,account,policy,measured,authority,slot_token,*,check):
    from django.db import transaction
    from django.utils import timezone
    from .resource_admission_r119 import lock
    from .career_ai_r139 import free_promo_priority_locked
    from .inference_gateway_r136 import _check_model_slot
    from .capacity_m27b import QUEUE
    from .models import ResourceAdmissionR119
    from accounts.supervision_rules_r179 import optional_plan
    if not transaction.get_autocommit() or not callable(check):raise ValueError('Independent reservation required')
    if optional_authority(lane,account)!=authority or capacity(policy)!=measured:raise ValueError('Optional authority changed')
    safe=measured[0]
    with transaction.atomic(durable=True):
        free_promo_priority_locked();_check_model_slot(slot_token)
        master,rows,day=_global_state_locked()
        meter=lock(OPTIONAL_METERS[lane]);limit=authority[-1]
        now=timezone.now();day=int(now.timestamp())//86400
        used,m=_effective_usage(master,rows,day)
        if type(meter.window) is not int or not 0<=meter.window<=day or type(meter.reserved_bytes) is not int or meter.reserved_bytes<0:raise ValueError('Invalid meter state')
        n=_current(meter,day);free=used['free_promo']
        if n>free:raise ValueError('Optional meter exceeds shared residual usage')
        queue=ResourceAdmissionR119.objects.filter(key__in=[QUEUE+str(i) for i in range(8)],window__gt=int(now.timestamp())).count()
        from .optional_shared_rules_r182 import released_seconds
        release=released_seconds(safe,used,m)
        if not optional_plan(accepted=True,enabled=True,budget='within',resource_ok=True,measured=safe,master=m,free_used=free,queue=queue,busy=False,paid_quiet=True,amount=RESERVE_SECONDS,free=True,limit=limit,used=n,verified_released=release):raise ValueError('Verified spare capacity unavailable')
        _write_global_locked(safe,'free_promo',master,rows,day)
        meter.window=day;meter.reserved_bytes=n+RESERVE_SECONDS;meter.save(update_fields=['window','reserved_bytes'])
        if optional_authority(lane,account)!=authority or capacity(policy)!=measured:raise ValueError('Optional authority changed')
        check()
