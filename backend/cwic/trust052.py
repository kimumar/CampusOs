"""Opt-in trusted login: password + single-use device proof; serialized sessions.
Software Ed25519 keys are not evidence of hardware integrity. Never activate the
strict policy until compatible mobile clients and keys have been verified.
"""
import os,secrets,hmac
from datetime import timedelta,datetime,timezone as tz
from django.conf import settings
from django.contrib.auth import authenticate,get_user_model
from django.db import transaction,IntegrityError
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.decorators import api_view,permission_classes,authentication_classes,throttle_classes
from rest_framework.permissions import AllowAny,IsAuthenticated
from rest_framework.exceptions import Throttled
from rest_framework.response import Response
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from accounts.auth_throttles import (LoginIPThrottle, reserve_password_attempt, password_verified, ChallengeThrottle,
    RefreshIPThrottle, RefreshCredentialThrottle, OAuthThrottle, DeviceSecurityThrottle, SessionStatusThrottle)
from .models import TrustedDevice,TrustedSession,TrustChallenge,ExternalIdentity
from accounts.legacy_sessions_r57 import marker as account_marker
from .trust_primitives052 import device_id,check_proof,token_digest
from .signing import issue


def enabled(): return getattr(settings,'CW_TRUST_ENABLED',False)
def invalid(): return Response({'detail':'Invalid or expired credentials/device proof.'},status=401)

def token_response(data, status=200):
    response=Response(data,status=status)
    response['Cache-Control']='private, no-store'
    return response

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([ChallengeThrottle])
def challenge(request):
    if not enabled():return Response(status=404)
    try:
        key=device_id(request.data.get('public_key'));purpose=request.data.get('purpose')
        if purpose not in {'login','refresh','oauth','link','unlink','rec_start','rec_finish','reauth','retire','logout'}:raise ValueError()
    except (ValueError,TypeError,AttributeError):return Response(status=400)
    nonce=secrets.token_urlsafe(32)
    TrustChallenge.objects.create(nonce=nonce,key_id=key,purpose=purpose,expires_at=timezone.now()+timedelta(minutes=3))
    return Response({'nonce':nonce,'expires_in':180})

def consume(data,purpose,binding=''):
    public=data.get('public_key');nonce=data.get('nonce');signature=data.get('signature');key=device_id(public)
    check_proof(public,signature,purpose,nonce,binding)
    # Conditional UPDATE prevents concurrent challenge reuse. Commit separately
    # from later credential checks so a failed login cannot replay the nonce.
    if TrustChallenge.objects.filter(nonce=nonce,key_id=key,purpose=purpose,used_at__isnull=True,expires_at__gt=timezone.now()).update(used_at=timezone.now())!=1:raise ValueError('Expired or used challenge')
    return key,public

@transaction.atomic
def certificate(user,device,session=None,*,projection=None):
    from .keyring055e import keyring
    from .distribution055f import offline_allowed
    from .subscription_rules055i import offline_hours
    from .access056 import decisions
    from accounts.business_m09 import current as business_policy
    from accounts.remote_enforcement_m11_r36 import pending_required
    from .models import TrustAccountState
    if not enabled():return None
    # Same lock order as login, refresh and device revocation. Never sign an
    # old user/device projection with the latest entitlement version.
    user=get_user_model().objects.select_for_update().filter(pk=user.pk,is_active=True,email_verified=True,is_staff=False,is_superuser=False).first()
    if user is None:return None
    device=TrustedDevice.objects.select_for_update().filter(pk=device.pk,user=user,revoked_at__isnull=True).first()
    if device is None:return None
    now=timezone.now()
    if session is not None:
        session=TrustedSession.objects.filter(pk=session.pk,user=user,device=device,revoked_at__isnull=True,expires_at__gt=now).first()
        if session is None or not hmac.compare_digest(session.password_marker,account_marker(user)):return None
    version=TrustAccountState.objects.filter(user=user).values_list('entitlement_version',flat=True).first() or 1
    access=decisions(user,now)
    _,policy=business_policy(now)
    distribution=getattr(settings,'CW_TRUST_DISTRIBUTION','store')
    # Signed trial/academic grants remain bounded independently of unlimited
    # verified Free local identity; premium retains its configured 48-hour maximum.
    hours=offline_hours(policy['offline_hours'],signed=access['paid_access']) if offline_allowed(distribution) else 0
    legal_pending=pending_required(user,{'terms','privacy'})
    if projection is not None:
        # Return only the canonical access fields already present in /me, even
        # when no certificate is issued. Detect same-version policy changes.
        projection.update({k:access[k] for k in ('state','paid_access','academic_access','expires_at','paid_expires_at','lifetime','features','paid_features','maintenance_mode','remote_disabled_features')})
        projection.update(account=str(user.pk),entitlement_version=version,free_local_access=access['features']['account'],offline_hours=hours,legal_pending=legal_pending)
    if not hours or not access['academic_access'] or not access['features']['academics'] or legal_pending:return None
    ring=keyring(os.environ)
    if not ring:return None
    integrity_end=None
    if getattr(settings,'CW_INTEGRITY_REQUIRED',False):
        from .models import TrustIntegrity
        from .integrity055d import verdict_current
        if session is None:return None
        verdict=TrustIntegrity.objects.filter(session=session,expires_at__gt=now).first()
        if not verdict_current(verdict,device.key_id):return None
        integrity_end=verdict.expires_at
    until=now+timedelta(hours=hours)
    if not access['lifetime']:
        coverage=access['paid_expires_at'] if access['paid_access'] else access['expires_at']
        if coverage is None:return None
        until=min(until,coverage)
    if session is not None:until=min(until,session.expires_at)
    if integrity_end is not None:until=min(until,integrity_end)
    if int(until.timestamp())<=int(now.timestamp()):return None
    kid,key=ring
    return issue(key,account=str(user.pk),device_key_id=device.key_id,key_id=kid,now=now,paid_until=until,scope=['academics','premium'] if access['paid_access'] else ['academics'],entitlement_version=version,hours=hours)

def pair(user,s):
    refresh=RefreshToken.for_user(user);refresh.set_exp(lifetime=timedelta(days=30));refresh['cw_sid']=str(s.pk);refresh['cw_device']=s.device.key_id
    raw=str(refresh);s.refresh_digest=token_digest(raw);s.expires_at=datetime.fromtimestamp(refresh['exp'],tz.utc)
    s.save(update_fields=['refresh_digest','expires_at'])
    # A restore key never outlives its source session; sliding refresh extends both.
    if os.environ.get('CW_RESTORE_ENABLED')=='1':
        from .models import AndroidRestoreCredentialR109
        AndroidRestoreCredentialR109.objects.filter(source_session=s,user=user,revoked_at__isnull=True).update(expires_at=s.expires_at)
    from .models import TrustAccountState
    cert=certificate(user,s.device,session=s)
    version=TrustAccountState.objects.filter(user=user).values_list('entitlement_version',flat=True).first() or 1
    return {'access':str(refresh.access_token),'refresh':raw,'offline_certificate':cert,'device_key_id':s.device.key_id,'entitlement_version':version,'account_id':str(user.pk)}

@transaction.atomic
def start_session(user,key,public,label=''):
    marker=account_marker(user)
    user=get_user_model().objects.select_for_update().get(pk=user.pk)
    if not hmac.compare_digest(marker,account_marker(user)):raise ValueError('Credentials changed; retry authentication')
    if not user.is_active or not user.email_verified:raise ValueError('Inactive account')
    if getattr(settings,'CW_OWNER_MFA_REQUIRED',False) and (user.is_staff or user.is_superuser):raise ValueError('Use the owner browser portal')
    from .device_retirement055h import lock_key
    if lock_key(key).retired_at:raise ValueError('Device key retired; use verified device recovery')
    device=TrustedDevice.objects.filter(user=user,key_id=key,revoked_at__isnull=True).first()
    if not device:
        if TrustedDevice.objects.filter(user=user,revoked_at__isnull=True).count()>=2:raise ValueError('Two device limit; revoke an old device first')
        # Revoked keys cannot silently re-enroll. New key + verified login required.
        if TrustedDevice.objects.filter(user=user,key_id=key).exists():raise ValueError('Device key revoked')
        device=TrustedDevice.objects.create(user=user,key_id=key,public_key=public,label=label[:80])
        if TrustedDevice.objects.filter(key_id=key).exclude(user=user).exists():
            from .models import DomainEvent
            DomainEvent.objects.create(key='trust:reuse:'+secrets.token_hex(16),kind='trust.device_reuse',payload={'account':str(user.pk),'device':key})
    replaced=TrustedSession.objects.filter(user=user,revoked_at__isnull=True).update(revoked_at=timezone.now())
    if replaced:
        from .account_trust055e import bump_entitlement
        bump_entitlement(user)
    from accounts.models import LegacyMobileSession
    LegacyMobileSession.objects.filter(user=user,revoked_at__isnull=True).update(revoked_at=timezone.now())
    s=TrustedSession.objects.create(user=user,device=device,refresh_digest='',password_marker=account_marker(user),expires_at=timezone.now()+timedelta(days=1))
    return pair(user,s)

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([LoginIPThrottle])
def login(request):
    if not enabled():return Response(status=404)
    try:
        key,public=consume(request.data,'login')
        email=request.data.get('email');password=request.data.get('password');label=request.data.get('label','')
        from accounts.auth_input_r106 import email_value, password_value
        email = email_value(email)
        if not email or not password_value(password) or not isinstance(label,str):raise ValueError()
        reserve_password_attempt(request)
        user=authenticate(request,email=email.strip().lower(),password=password)
        if user:password_verified(request)
        if not user:return invalid()
        if not user.email_verified:return Response({"detail":"Verify your email before logging in.","code":"email_verification_required"},status=403)
        return token_response(start_session(user,key,public,label))
    except (ValueError,TypeError,AttributeError,IntegrityError):return invalid()

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([RefreshIPThrottle, RefreshCredentialThrottle])
def refresh(request):
    if not enabled():return Response(status=404)
    try:
        raw=request.data.get('refresh');digest=token_digest(raw)
        from .trust_rotation_r204 import rotation_binding, remember, recover, clear as clear_rotation
        operation=request.data.get('rotation_id')
        try:
            key,_=consume(request.data,'refresh',rotation_binding(digest,operation))
        except (ValueError,TypeError,AttributeError,ValidationError):
            # Proof/challenge rejection happens before credential rotation. It
            # must not be misreported as confirmed revocation of the session.
            return token_response({'detail':'Device proof needs fresh verification.','code':'refresh_proof_rejected'},status=409)
        old=RefreshToken(raw)
        with transaction.atomic():
            # Match login/recovery lock order: account first, then session.
            u=get_user_model().objects.select_for_update().get(pk=old['user_id'])
            s=TrustedSession.objects.select_for_update().select_related('device').get(pk=old['cw_sid'],user=u,revoked_at__isnull=True,expires_at__gt=timezone.now(),device__revoked_at__isnull=True,device__user=u)
            if not u.is_active or not u.email_verified or key!=s.device.key_id or old.get('cw_device')!=key or str(old.get('user_id'))!=str(u.pk) or not hmac.compare_digest(s.password_marker,account_marker(u)):raise ValueError()
            if getattr(settings,'CW_OWNER_MFA_REQUIRED',False) and (u.is_staff or u.is_superuser):raise ValueError('Use owner browser portal')
            if not hmac.compare_digest(s.refresh_digest,digest):
                try:
                    successor=recover(s,digest,operation,settings.SECRET_KEY)
                except RuntimeError:
                    return token_response({'detail':'Session renewal temporarily unavailable.','code':'refresh_recovery_unavailable'},status=503)
                if successor is not None:
                    current=RefreshToken(successor)
                    # A retry never extends the refresh or offline entitlement lifetime.
                    return token_response({'access':str(current.access_token),'refresh':successor,'offline_certificate':None,'device_key_id':key,'account_id':str(u.pk)})
                clear_rotation(s)
                s.revoked_at=timezone.now();s.save(update_fields=['revoked_at'])
                from .restore_r109 import revoke_restore
                revoke_restore(u, s.device)
                from .account_trust055e import bump_entitlement
                from .models import DomainEvent
                bump_entitlement(u)
                DomainEvent.objects.create(key='trust:replay:'+secrets.token_hex(16),kind='trust.refresh_replay',payload={'account':str(u.pk)})
                return token_response({'detail':'Session revoked or expired.','code':'refresh_session_rejected'},status=401)
            result=pair(u,s)
            remember(s,digest,operation,result['refresh'],settings.SECRET_KEY)
            return token_response(result)
    except (ValueError,TypeError,AttributeError,KeyError,TokenError,TrustedSession.DoesNotExist,get_user_model().DoesNotExist,ValidationError):return token_response({'detail':'Session revoked or expired.','code':'refresh_session_rejected'},status=401)

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([DeviceSecurityThrottle])
def devices(request):
    if not enabled():return Response(status=404)
    if request.method=='GET':
        return Response({'results':list(TrustedDevice.objects.filter(user=request.user,revoked_at__isnull=True).order_by('created_at').values('key_id','label','created_at')), 'current_key_id':request.auth.get('cw_device') if request.auth else None})
    key=request.data.get('key_id');password=request.data.get('password')
    try:fresh=action_reauth(request)
    except Throttled:raise
    except Exception:return invalid()
    with transaction.atomic():
        user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
        if not hmac.compare_digest(account_marker(user),account_marker(request.user)) or not active_action_session(request,user) or not reauth_still_linked(user,fresh):return invalid()
        d=TrustedDevice.objects.filter(user=request.user,key_id=key,revoked_at__isnull=True).first()
        if not d:return Response(status=404)
        d.revoked_at=timezone.now();d.save(update_fields=['revoked_at']);TrustedSession.objects.filter(device=d,revoked_at__isnull=True).update(revoked_at=d.revoked_at)
        from .restore_r109 import revoke_restore
        revoke_restore(user,d)
        from .account_trust055e import bump_entitlement
        bump_entitlement(request.user)
    return Response({'revoked':True})

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def logout(request):
    sid=request.auth.get('cw_sid') if request.auth else None
    revoked=False
    if sid:
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
            session=TrustedSession.objects.select_for_update().filter(pk=sid,user=user).first()
            revoked=bool(TrustedSession.objects.filter(pk=sid,user=user,revoked_at__isnull=True).update(revoked_at=timezone.now()))
            if session:
                from .trust_rotation_r204 import clear as clear_rotation
                clear_rotation(session)
                from .restore_r109 import revoke_restore
                revoke_restore(user,session.device)
            if revoked:
                from .account_trust055e import bump_entitlement
                bump_entitlement(user)
    return Response({'revoked':revoked})

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([OAuthThrottle])
def oauth(request):
    if not enabled():return Response(status=404)
    import jwt
    from .oidc052 import verify_identity
    try:
        provider=request.data.get('provider');assertion=request.data.get('identity_token');key,public=consume(request.data,'oauth',token_digest(assertion))
        claims=verify_identity(provider,assertion,request.data.get('nonce'))
        identity=ExternalIdentity.objects.select_related('user').filter(provider=provider,subject=claims['sub']).first()
        if identity:
            return token_response(start_session(identity.user,key,public))
        if request.data.get('register') is not True:return Response({'detail':'Link this provider from your verified Campus Walk account first, or create a new account.'},status=409)
        # Explicit registration only. Never link by email match. First-party
        # verified email claim required; Apple may omit it on subsequent logins.
        from accounts.auth_input_r106 import email_value
        email=email_value(claims.get('email'));verified=claims.get('email_verified')
        if not email or not (verified is True or (isinstance(verified,str) and verified=='true')):raise ValueError('Provider verified email required')
        from django.core.validators import validate_email
        validate_email(email)
        from accounts.auth_throttles import RegisterThrottle
        from rest_framework.exceptions import Throttled
        registration_throttle=RegisterThrottle()
        if not registration_throttle.allow_request(request,None):
            raise Throttled(wait=registration_throttle.wait())
        from accounts.models import StudentProfile,CampusBusinessSettings,ReferralPartner,PartnerReferralCode,ReferralAttribution,StudentReferralCode,StudentReferralAttribution
        from accounts.student_referrals import ensure_code
        code=request.data.get('referral_code','')
        if not isinstance(code,str) or len(code)>24:raise ValueError('Invalid referral code')
        code=code.strip().upper()
        with transaction.atomic():
            now=timezone.now()
            from accounts.business_m09 import current as business_policy
            _,business_config=business_policy(now)
            if not business_config['registration_enabled'] or business_config['maintenance_mode']:
                return Response({'detail':'Registration is temporarily unavailable.'},status=503)
            from accounts.legal_acceptance_m11_r35 import locked, registration_proof, record_registration
            locked()
            CampusBusinessSettings.current()
            CampusBusinessSettings.objects.select_for_update().get(pk=1)
            # Serialize identity creation with password/web registration. Recheck
            # after acquiring the locks, rather than trusting a pre-lock snapshot.
            if get_user_model().objects.filter(email__iexact=email).exists() or ExternalIdentity.objects.filter(provider=provider,subject=claims['sub']).exists():
                return Response({'detail':'An account already uses this email or provider. Sign in and explicitly link the provider if needed.'},status=409)
            _,business_config=business_policy()
            if not business_config["registration_enabled"] or business_config["maintenance_mode"]:
                return Response({"detail":"Registration is temporarily unavailable."},status=503)
            try: legal_ids=registration_proof(request.data.get('legal_acknowledgements'))
            except ValueError: return Response({'detail':'Review and accept the latest registration documents.'},status=409)
            days=business_config['trial_days']
            user=get_user_model().objects.create_user(email=email,password=None,email_verified=True,trial_duration_days=days)
            record_registration(user, legal_ids)
            from .trial_identity055e import claim_trial
            if claim_trial(user,provider,claims['sub']):
                user.trial_started_at=now;user.trial_expires_at=now+timedelta(days=days)
                user.save(update_fields=['trial_started_at','trial_expires_at'])
            StudentProfile.objects.create(user=user);ensure_code(user)
            if code:
                partner=ReferralPartner.objects.filter(code=code,active=True).first()
                if partner is None:
                    alias=PartnerReferralCode.objects.select_related('partner').filter(code=code,active=True,partner__active=True).first();partner=alias.partner if alias else None
                if partner:ReferralAttribution.objects.create(user=user,partner=partner)
                else:
                    invitation=StudentReferralCode.objects.filter(code=code,user__is_active=True,user__email_verified=True,user__is_staff=False,user__is_superuser=False).first()
                    if invitation and invitation.user_id!=user.pk:
                        from accounts.referral_binding_m13 import register_referral
                        register_referral(user,invitation.user)
            ExternalIdentity.objects.create(user=user,provider=provider,subject=claims['sub'])
            return token_response(start_session(user,key,public),status=201)
    except (ValueError,TypeError,AttributeError,KeyError,IntegrityError,ValidationError,jwt.PyJWTError,OSError):return invalid()

def action_reauth(request):
    password=request.data.get('password')
    from accounts.auth_input_r106 import password_value
    from accounts.auth_throttles import browser_admit
    if password_value(password) and request.user.has_usable_password():
        adapter,wait=browser_admit(request,email=request.user.email,password=True)
        if wait:
            from rest_framework.exceptions import Throttled
            raise Throttled(wait=wait)
        if request.user.check_password(password):
            password_verified(adapter)
            return None
    data=request.data.get('reauth')
    if not isinstance(data,dict):raise ValueError('Fresh authentication required')
    from .oidc052 import verify_identity
    provider=data.get('provider');assertion=data.get('identity_token')
    key,_=consume(data,'reauth',token_digest(assertion))
    if request.auth.get('cw_device')!=key:raise ValueError('Wrong device')
    claims=verify_identity(provider,assertion,data.get('nonce'))
    if not ExternalIdentity.objects.filter(user=request.user,provider=provider,subject=claims['sub']).exists():raise ValueError('Provider not linked')
    return provider,claims['sub']

def active_action_session(request,user):
    token=request.auth
    if not token or not token.get("cw_sid"):return False
    return TrustedSession.objects.filter(pk=token.get("cw_sid"),user=user,device__user=user,device__key_id=token.get("cw_device"),device__revoked_at__isnull=True,revoked_at__isnull=True,expires_at__gt=timezone.now(),password_marker=account_marker(user)).exists()

def reauth_still_linked(user,proof):
    return proof is None or ExternalIdentity.objects.filter(user=user,provider=proof[0],subject=proof[1]).exists()

@api_view(['POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([DeviceSecurityThrottle])
def link_identity(request):
    if not enabled():return Response(status=404)
    import jwt
    from .oidc052 import verify_identity
    try:
        password=request.data.get('password');provider=request.data.get('provider');assertion=request.data.get('identity_token')
        if not request.user.email_verified:return invalid()
        fresh=action_reauth(request)
        key,_=consume(request.data,'link',token_digest(assertion))
        if request.auth.get('cw_device')!=key:return invalid()
        claims=verify_identity(provider,assertion,request.data.get('nonce'))
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if not hmac.compare_digest(account_marker(user),account_marker(request.user)) or not active_action_session(request,user) or not reauth_still_linked(user,fresh):return invalid()
            existing,created=ExternalIdentity.objects.get_or_create(provider=provider,subject=claims['sub'],defaults={'user':user})
            if existing.user_id!=request.user.pk:return Response(status=409)
            if getattr(settings,'CW_TRIAL_IDENTITY_ENABLED',False) and user.trial_started_at is not None:
                from .trial_identity055e import record_existing
                record_existing(user,provider,claims['sub'])
        return Response({'linked':True})
    except (ValueError,TypeError,AttributeError,KeyError,IntegrityError,ValidationError,jwt.PyJWTError,OSError):return invalid()

@api_view(['GET','POST'])
@permission_classes([IsAuthenticated])
@throttle_classes([DeviceSecurityThrottle])
def identities(request):
    if not enabled():return Response(status=404)
    if request.method=='GET':return Response({'results':list(ExternalIdentity.objects.filter(user=request.user).values_list('provider',flat=True)),'has_password':request.user.has_usable_password()})
    try:
        provider=request.data.get('provider');password=request.data.get('password')
        if provider not in {'google','apple'}:return invalid()
        fresh=action_reauth(request)
        key,_=consume(request.data,'unlink',provider)
        if request.auth.get('cw_device')!=key:return invalid()
        with transaction.atomic():
            user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if not hmac.compare_digest(account_marker(user),account_marker(request.user)) or not active_action_session(request,user) or not reauth_still_linked(user,fresh):return invalid()
            if not user.has_usable_password() and not ExternalIdentity.objects.filter(user=user).exclude(provider=provider).exists():
                return Response({'detail':'Keep at least one usable sign-in method.'},status=409)
            if not user.has_usable_password() and fresh and fresh[0]==provider:
                return Response({'detail':'Verify the linked provider that will remain.'},status=409)
            removed,_=ExternalIdentity.objects.filter(user=user,provider=provider).delete()
            if removed:
                from .models import DomainEvent
                DomainEvent.objects.create(key='trust:unlink:'+secrets.token_hex(16),kind='trust.provider_unlinked',payload={'account':str(user.pk),'provider':provider})
        return Response({'unlinked':bool(removed)})
    except Throttled:raise
    except Exception:return invalid()

from accounts.refresh056 import VerifiedRefreshSerializer as LegacyRefreshSerializer, VerifiedRefreshView as LegacyRefreshView

@api_view(['GET'])
@permission_classes([IsAuthenticated])
@throttle_classes([SessionStatusThrottle])
def entitlement(request):
    if not enabled():return Response(status=404)
    sid=request.auth.get('cw_sid') if request.auth else None
    with transaction.atomic():
        user=get_user_model().objects.select_for_update().get(pk=request.user.pk)
        s=TrustedSession.objects.select_for_update().select_related('device').filter(pk=sid,user=user,revoked_at__isnull=True,expires_at__gt=timezone.now(),device__revoked_at__isnull=True,device__user=user,device__key_id=request.auth.get('cw_device')).first() if sid else None
        if not s or not user.is_active or not user.email_verified or not hmac.compare_digest(s.password_marker,account_marker(user)):return token_response({'detail':'Session no longer authorized.','code':'refresh_session_rejected'},status=403)
        from .models import TrustAccountState
        version=TrustAccountState.objects.filter(user=user).values_list('entitlement_version',flat=True).first() or 1
        projection={}
        token=certificate(user,s.device,session=s,projection=projection)
        if not projection or projection['entitlement_version']!=version:return token_response({'detail':'Entitlement changed; retry verification.','code':'entitlement_projection_changed'},status=409)
        response=Response({'offline_certificate':token,'device_key_id':s.device.key_id,'entitlement_version':version,'offline_projection':projection})
        response['Cache-Control']='private, no-store'
        return response
