"""Account-metered, device-bound offline grants. Issuance debits the entire pack;
unused, expired or unreported units are never refunded or reassigned.
"""
import os
from datetime import datetime,time,timedelta
from zoneinfo import ZoneInfo
from django.db import transaction
from django.utils import timezone
from .models import AcademicOfflineGrantR99, StudentUser
from .academic_quota_m24 import consume, current
from .academic_quota_rules_m24 import window, offline_report_state


class GrantConflict(ValueError):pass


def _verified_session(request, owner, now):
    """Recheck the existing trusted-session witness inside the user transaction.
    The API authenticator already consumed the one-use request proof; never
    consume it again. Lock the session so a concurrent revocation cannot race
    a grant write. No new session store or token is issued.
    """
    from django.conf import settings
    from django.core.exceptions import ValidationError
    from cwic.models import TrustedSession
    from .legacy_sessions_r57 import marker
    if not owner.is_active or not owner.email_verified or owner.is_staff or owner.is_superuser:
        raise PermissionError('Verified student required')
    token=request.auth
    if not getattr(settings,'CW_REQUEST_PROOF_REQUIRED',False) or not token or not hasattr(token,'get') or not token.get('cw_sid') or not token.get('cw_device'):
        raise PermissionError('Verified device required')
    try:
        session=TrustedSession.objects.select_for_update().filter(pk=token.get('cw_sid'),user=owner,device__user=owner,device__key_id=token.get('cw_device'),revoked_at__isnull=True,device__revoked_at__isnull=True,expires_at__gt=now,password_marker=marker(owner)).first()
    except (ValueError,TypeError,ValidationError):
        raise PermissionError('Verified device required') from None
    if not session:raise PermissionError('Verified device required')
    return session


@transaction.atomic
def reserve(request, feature, gate, operation, amount, expected_window):
    from django.conf import settings
    from cwic.access056 import decisions, allowed
    from cwic.distribution055f import offline_allowed
    from cwic.keyring055e import keyring
    from cwic.models import TrustedSession,TrustAccountState
    from cwic.signing import issue, unb64
    import json
    from .remote_enforcement_m11_r36 import pending_required
    from uuid import UUID
    from .academic_quota_rules_m24 import CATALOGUE
    if feature not in CATALOGUE or CATALOGUE[feature][1] not in {'day','week','month'} or type(amount) is not int or not 1<=amount<=100 or not isinstance(operation,str) or str(UUID(operation))!=operation:raise ValueError('Invalid reservation')
    owner=StudentUser.objects.select_for_update().get(pk=request.user.pk)
    now=timezone.now()
    start,end=window(feature,now)
    if str(start)!=expected_window:raise GrantConflict('Allowance window reset')
    if not allowed(owner,gate,now) or pending_required(owner,{'terms','privacy'}):raise PermissionError('Academic access unavailable')
    if not owner.is_active or not owner.email_verified or owner.is_staff or owner.is_superuser:raise PermissionError('Verified student required')
    if decisions(owner,now)['paid_access']:return {'limited':False,'remaining':None}
    token=request.auth
    if not getattr(settings,'CW_REQUEST_PROOF_REQUIRED',False) or not offline_allowed(getattr(settings,'CW_TRUST_DISTRIBUTION','store')) or token is None or not hasattr(token,'get') or not token.get('cw_sid'):
        raise PermissionError('Verified device proof required to reserve offline units')
    session=_verified_session(request,owner,now)
    device=token.get('cw_device')
    revision,_=current()
    version=TrustAccountState.objects.filter(user=owner).values_list('entitlement_version',flat=True).first() or 1
    prior=AcademicOfflineGrantR99.objects.filter(user=owner,feature=feature,window_start=start,operation=operation).first()
    if prior:
        if prior.reported_spent or prior.device_key_id!=device or prior.amount!=amount or prior.expires_at<=now or prior.entitlement_version!=version or prior.policy_revision!=revision:
            raise GrantConflict('Existing reservation cannot be transferred, renewed or changed')
        # Pre-R120 certificates cannot be spent by the revised client. Fail
        # explicitly rather than stranding a pending retry or charging it again.
        try:
            old_scope=json.loads(unb64(prior.certificate.split('.')[0]))['scope']
        except (AttributeError,ValueError,KeyError,TypeError):
            raise GrantConflict('Existing reservation certificate unavailable')
        if 'quota-policy:'+str(revision) not in old_scope:
            raise GrantConflict('Existing reservation uses a previous certificate format')
        return {'limited':True,'reset_date':str(end),'grant':prior.certificate,'expires_at':prior.expires_at.isoformat(),'policy_revision':prior.policy_revision}
    ring=keyring(os.environ)
    if not ring:raise PermissionError('Offline signing unavailable')
    expiry=min(datetime.combine(end,time.min,tzinfo=ZoneInfo('Africa/Lagos')),now+timedelta(hours=24),session.expires_at)
    if int(expiry.timestamp())<=int(now.timestamp()):raise GrantConflict('Allowance window reset')
    kid,key=ring
    scopes=['quota:'+feature,'quota-id:'+operation,'quota-units:'+str(amount),'quota-window:'+str(start),'quota-policy:'+str(revision)]
    cert=issue(key,account=str(owner.pk),device_key_id=device,key_id=kid,now=now,paid_until=expiry,scope=scopes,entitlement_version=version,hours=24)
    # Distinct namespace from connected operations. Old clients cannot convert
    # an already consumed connected request into an offline grant.
    result=consume(owner,feature,{'offline_grant_r99':operation},amount,now=now,required_feature=gate)
    if not result['limited']:return result
    if current()[0]!=revision:raise GrantConflict('Allowance policy changed; retry')
    AcademicOfflineGrantR99.objects.create(user=owner,feature=feature,operation=operation,window_start=start,device_key_id=device,amount=amount,certificate=cert,expires_at=expiry,entitlement_version=version,policy_revision=revision)
    return {**result,'grant':cert,'expires_at':expiry.isoformat(),'policy_revision':revision}


@transaction.atomic
def reconcile(request, reports, *, resolve_conflicts=False):
    """Usage reporting never releases prepaid quota, even after expiry."""
    from django.conf import settings
    from cwic.models import TrustedSession
    from cwic.access056 import allowed
    from .remote_enforcement_m11_r36 import pending_required
    from datetime import date
    import uuid
    if not isinstance(reports,list) or not 1<=len(reports)<=100:raise ValueError('Invalid report batch')
    owner=StudentUser.objects.select_for_update().get(pk=request.user.pk);now=timezone.now()
    if not allowed(owner,'academics',now) or pending_required(owner,{'terms','privacy'}):raise PermissionError('Academic access unavailable')
    token=request.auth
    if not getattr(settings,'CW_REQUEST_PROOF_REQUIRED',False) or not token or not hasattr(token,'get') or not token.get('cw_sid'):raise PermissionError('Verified device required')
    session=_verified_session(request,owner,now)
    seen=set();states=[];core_reported={"paid_academic":0,"free_promo":0}
    for report in reports:
        if not isinstance(report,dict) or set(report)!={'feature','window','operation','spent'}:raise ValueError('Invalid report')
        feature,window_id,operation,spent=(report[k] for k in ('feature','window','operation','spent'))
        if not all(isinstance(x,str) for x in (feature,window_id,operation)) or len(feature)>40 or str(uuid.UUID(operation))!=operation or type(spent) is not int or not 0<=spent<=100:raise ValueError('Invalid report')
        start=date.fromisoformat(window_id)
        if str(start)!=window_id:raise ValueError('Invalid window')
        identity=(feature,start,operation)
        if identity in seen:raise ValueError('Duplicate report')
        seen.add(identity)
        grant=AcademicOfflineGrantR99.objects.select_for_update().filter(user=owner,feature=feature,window_start=start,operation=operation,device_key_id=token.get('cw_device')).first()
        high_water,conflict=offline_report_state(grant.amount if grant else None,grant.reported_spent if grant else None,spent)
        if conflict and not resolve_conflicts:raise GrantConflict('Grant conflict; no allowance was restored')
        if not conflict and high_water>grant.reported_spent:
            delta=high_water-grant.reported_spent
            grant.reported_spent=high_water;grant.save(update_fields=['reported_spent'])
            if feature=='ai_core':
                from cwic.capacity_rules_m27b import offline_core_lane
                lane=offline_core_lane(grant.certificate)
                if lane is not None:core_reported[lane]+=delta
        if resolve_conflicts:
            states.append({'feature':feature,'window':window_id,'operation':operation,'spent':grant.reported_spent if grant else None,'blocked':bool(conflict)})
    from cwic.capacity_m27b import telemetry
    for lane,amount in core_reported.items():
        if amount:telemetry(lane,'offline_reported',amount)
    return {'reported':len(seen),'restored_units':0,**({'states':states} if resolve_conflicts else {})}


@transaction.atomic
def reserve_ai_core(request, data, operation, authorize):
    """Small prepaid Campus AI core pack. Not an additional feature allowance.
    Debit the same core bucket used by chat and generation before signing; no
    release/refund on expiry, retry or device loss. Native trusted devices only.
    """
    import json
    from uuid import UUID, uuid5
    from django.conf import settings
    from cwic.models import TrustedSession, TrustAccountState
    from cwic.chat_service_r161 import owner as chat_owner, authority
    from cwic.access056 import decisions
    from cwic.capacity_m27b import current as capacity
    from cwic.ai_quota_m25b import reserve_core_locked
    from cwic.ai_quota_rules_m25b import windows, require_request_id
    from cwic.distribution055f import offline_allowed
    from cwic.keyring055e import keyring
    from cwic.signing import issue, unb64
    if not isinstance(data,dict) or set(data)!={'action','amount','expected_window'} or data['action']!='prepare_local' or type(data['amount']) is not int or not 1<=data['amount']<=5:
        raise ValueError('Invalid core reservation')
    operation=require_request_id(operation); amount=data['amount']
    if not authorize():raise PermissionError('Academic access unavailable')
    u=StudentUser.objects.select_for_update().get(pk=request.user.pk)
    now=timezone.now();period=windows(now);start,end=period['day'],period['next_day']
    if data['expected_window']!=str(start):raise GrantConflict('Core allowance window reset')
    auth=authority(chat_owner(u));paid=bool(decisions(u,now)['paid_access']);revision=capacity()[0]
    token=request.auth
    if not getattr(settings,'CW_REQUEST_PROOF_REQUIRED',False) or not offline_allowed(getattr(settings,'CW_TRUST_DISTRIBUTION','store')) or token is None or not hasattr(token,'get') or not token.get('cw_sid'):
        raise PermissionError('Verified native device required')
    session=_verified_session(request,u,now)
    device=token.get('cw_device')
    version=TrustAccountState.objects.filter(user=u).values_list('entitlement_version',flat=True).first() or 1
    tier='plus' if paid else 'free'
    scopes=['quota:ai_core','quota-id:'+operation,'quota-units:'+str(amount),'quota-window:'+str(start),'quota-policy:'+str(revision),'quota-tier:'+tier]
    def check():
        if windows(timezone.now())['day']!=start or not authorize() or authority(chat_owner(u))!=auth or bool(decisions(chat_owner(u))['paid_access'])!=paid or capacity()[0]!=revision or (TrustAccountState.objects.filter(user=u).values_list('entitlement_version',flat=True).first() or 1)!=version:
            raise PermissionError('Core reservation access changed')
    prior=AcademicOfflineGrantR99.objects.filter(user=u,feature='ai_core',window_start=start,operation=operation).first()
    if prior:
        if prior.reported_spent or prior.device_key_id!=device or prior.amount!=amount or prior.expires_at<=now or prior.entitlement_version!=version or prior.policy_revision!=revision:
            raise GrantConflict('Existing core reservation cannot be transferred, renewed or changed')
        if json.loads(unb64(prior.certificate.split('.')[0]))['scope']!=sorted(scopes):raise GrantConflict('Core reservation tier changed')
        check();return {'grant':prior.certificate,'policy_revision':revision,'account':str(u.pk),'paid':paid,'amount':amount,'window':str(start)}
    ring=keyring(os.environ)
    if not ring:raise PermissionError('Offline signing unavailable')
    expiry=min(datetime.combine(end,time.min,tzinfo=ZoneInfo('Africa/Lagos')),now+timedelta(hours=24),session.expires_at)
    if int(expiry.timestamp())<=int(now.timestamp()):raise GrantConflict('Core allowance window reset')
    kid,key=ring
    cert=issue(key,account=str(u.pk),device_key_id=device,key_id=kid,now=now,paid_until=expiry,scope=scopes,entitlement_version=version,hours=24)
    # Deterministic distinct keys, inside the same user lock and transaction.
    # A failed debit rolls the whole pack back; no partially authorized grant.
    for index in range(amount):
        reserve_core_locked(u,str(uuid5(UUID(operation),'campus-walk:offline-core:'+str(index))),now,payload={'offline_core_pack':operation})
    check()
    AcademicOfflineGrantR99.objects.create(user=u,feature='ai_core',operation=operation,window_start=start,device_key_id=device,amount=amount,certificate=cert,expires_at=expiry,entitlement_version=version,policy_revision=revision)
    from cwic.capacity_m27b import telemetry
    telemetry('paid_academic' if paid else 'free_promo','offline_prepaid',amount)
    return {'grant':cert,'policy_revision':revision,'account':str(u.pk),'paid':paid,'amount':amount,'window':str(start)}
