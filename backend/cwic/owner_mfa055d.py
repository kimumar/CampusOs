"""Staff browser MFA, with encrypted authenticator seed and one-use recovery codes.
No password-only reset once enrolled; recovery codes are displayed exactly once.
"""
import base64,hashlib,hmac,os,secrets,time,uuid
from datetime import timedelta
from urllib.parse import urlencode
from django.conf import settings
from django.contrib.auth import get_user_model,logout
from django.db import transaction
from django.http import HttpResponseForbidden,HttpResponseRedirect
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from cryptography.fernet import Fernet,MultiFernet
from .models import OwnerMFA,OwnerMFABootstrap,DomainEvent
from .trust_rules055d import totp_step
from .trust_lifecycle055f import fresh_pending
from .incident_resume056 import INCIDENT_PATH,step_up_url,resume_url

PATH='/control/security/mfa/'
def cipher():
    keys=[os.environ['CW_OWNER_MFA_KEY']]+list(filter(None,os.environ.get('CW_OWNER_MFA_PREVIOUS_KEYS','').split(',')))
    if len(keys)>5:raise ValueError('Too many MFA encryption keys')
    return MultiFernet([Fernet(key.encode()) for key in keys])

def bootstrap_hash(user,code):
    return hmac.new(settings.SECRET_KEY.encode(),f'owner-enrollment/v1:{user.pk}:{code}'.encode(),hashlib.sha256).hexdigest()

def use_bootstrap(user,code):
    with transaction.atomic():
        if current_privilege(user,lock=True) is None:return False
        row=OwnerMFABootstrap.objects.select_for_update().filter(user=user,expires_at__gt=timezone.now(),attempts__lt=5).first()
        if not row:return False
        row.attempts+=1;row.save(update_fields=['attempts'])
        if not hmac.compare_digest(row.digest,bootstrap_hash(user,code)):return False
        row.delete();return True
def code_hash(user,code):return hmac.new(settings.SECRET_KEY.encode(),f'owner-recovery/v1:{user.pk}:{code}'.encode(),hashlib.sha256).hexdigest()
def privileged(user):return user.is_authenticated and user.is_active and (user.is_staff or user.is_superuser)
def stamp(request,row):
    request.session.cycle_key()
    request.session['cw_owner_mfa']={'uid':str(request.user.pk),'generation':str(row.generation),'at':int(time.time())}
def current_privilege(user,*,lock=False):
    query=get_user_model().objects
    if lock:query=query.select_for_update()
    current=query.filter(pk=user.pk,is_active=True).first()
    if current is None or not privileged(current) or (current.is_staff,current.is_superuser)!=(user.is_staff,user.is_superuser) or not hmac.compare_digest(current.get_session_auth_hash(),user.get_session_auth_hash()):return None
    return current

def verified(request,row):
    if not privileged(request.user) or row is None or row.user_id!=request.user.pk:return False
    current=get_user_model().objects.filter(pk=request.user.pk,is_active=True).first()
    if current is None or not privileged(current) or (current.is_staff,current.is_superuser)!=(request.user.is_staff,request.user.is_superuser) or not hmac.compare_digest(current.get_session_auth_hash(),request.user.get_session_auth_hash()):return False
    data=request.session.get('cw_owner_mfa',{})
    if not (row and isinstance(data,dict) and data.get('uid')==str(request.user.pk) and data.get('generation')==str(row.generation) and type(data.get('at')) is int and 0<=time.time()-data['at']<=900):return False
    return OwnerMFA.objects.filter(user_id=request.user.pk,generation=row.generation).exists()

def locked_owner_write(request, *, require_mfa=True):
    """Use within an existing atomic owner write, before resource locks."""
    actor=current_privilege(request.user,lock=True)
    if actor is None or not actor.is_staff or not actor.is_superuser:return False
    if not require_mfa and not getattr(settings,'CW_OWNER_MFA_REQUIRED',False):return True
    row=OwnerMFA.objects.select_for_update().filter(user=actor).first()
    return verified(request,row) and 0<=time.time()-request.session['cw_owner_mfa']['at']<=300

class OwnerMFAMiddleware:
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        if getattr(settings,'CW_OWNER_MFA_REQUIRED',False) and privileged(request.user):
            # Gate every authenticated staff browser path, including partner and audit routes.
            if request.path not in {PATH,'/admin/logout/'}:
                row=OwnerMFA.objects.filter(user=request.user).first()
                if not verified(request,row) or (request.method not in ('GET','HEAD','OPTIONS') and time.time()-request.session.get('cw_owner_mfa',{}).get('at',0)>300):
                    if request.path.startswith('/api/') or request.method not in ('GET','HEAD'):return HttpResponseForbidden('Verify owner MFA again before retrying this action (five-minute write authorization).')
                    if request.method=='GET' and request.path==INCIDENT_PATH and request.user.is_superuser and settings.CW_TRUST_ENABLED:
                        return HttpResponseRedirect(step_up_url(request.GET.get('incident','')))
                    return HttpResponseRedirect(PATH)
        return self.get_response(request)

def audit(user,kind):
    DomainEvent.objects.create(key='trust:mfa:'+uuid.uuid4().hex,kind=kind,payload={'account':str(user.pk)})

def verify_factor(row,code):
    now=timezone.now()
    if row.locked_until and row.locked_until>now:return False
    step=totp_step(cipher().decrypt(row.encrypted_secret.encode()),code,now.timestamp(),row.last_step)
    recovery=code_hash(row.user,code)
    match=next((i for i,x in enumerate(row.recovery_hashes) if hmac.compare_digest(x,recovery)),None)
    if step is None and match is None:
        row.failures=min(row.failures+1,10)
        if row.failures>=5:row.locked_until=now+timedelta(minutes=5)
        row.save(update_fields=['failures','locked_until']);return False
    if step is not None:row.last_step=step
    else:row.recovery_hashes.pop(match)
    row.failures=0;row.locked_until=None
    row.save(update_fields=['last_step','recovery_hashes','failures','locked_until']);return True

@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def mfa(request):
    if not getattr(settings,'CW_OWNER_MFA_REQUIRED',False) or not privileged(request.user):return HttpResponseForbidden()
    user=request.user
    if current_privilege(user) is None:return HttpResponseForbidden('Privilege changed.')
    row=OwnerMFA.objects.filter(user=user).first();context={'enrolled':bool(row),'verified':verified(request,row)}
    if request.method=='GET':
        if request.GET.get('step_up')=='1':context['verified']=False
        return render(request,'cwic/owner_mfa055d.html',context)
    action=request.POST.get('action','');password=request.POST.get('password','');code=request.POST.get('code','').strip()
    if action=='logout':logout(request);return HttpResponseRedirect('/admin/login/')
    # Reuse the existing shared, durable password admission policy. This also
    # bounds password guessing before MFA enrollment, when no factor row exists.
    from accounts.auth_throttles import browser_admit, LoginIPThrottle, password_verified
    from accounts.auth_input_r106 import password_value
    adapter,wait=browser_admit(request,LoginIPThrottle,email=user.email,password=True)
    if wait:
        context['error']='Verification temporarily limited. Please retry later.'
        response=render(request,'cwic/owner_mfa055d.html',context,status=429)
        response['Retry-After']=str(wait)
        return response
    if row and row.locked_until and row.locked_until>timezone.now():
        context['error']='Verification failed or temporarily locked.'
        return render(request,'cwic/owner_mfa055d.html',context,status=403)
    if not password_value(password) or len(code)>80 or not user.check_password(password):
        # Enrolled accounts retain the existing factor-specific lockout as well.
        if row:
            with transaction.atomic():
                if current_privilege(user,lock=True) is None:return HttpResponseForbidden('Privilege changed.')
                locked=OwnerMFA.objects.select_for_update().filter(pk=row.pk,generation=row.generation).first()
                if locked is None:return HttpResponseForbidden('MFA changed.')
                if not locked.locked_until or locked.locked_until<=timezone.now():
                    locked.failures=min(locked.failures+1,10)
                    if locked.failures>=5:locked.locked_until=timezone.now()+timedelta(minutes=5)
                    locked.save(update_fields=['failures','locked_until'])
        context['error']='Verification failed.';return render(request,'cwic/owner_mfa055d.html',context,status=403)
    password_verified(adapter)
    if not row:
        # First enrollment requires a recently verified password; the pending secret is encrypted in session.
        if action=='start':
            bootstrap=request.POST.get('bootstrap','')
            if len(bootstrap)>80 or not use_bootstrap(user,bootstrap):return HttpResponseForbidden('Obtain a single-use enrollment code from the authorized server operator.')
            raw=secrets.token_bytes(20);encoded=base64.b32encode(raw).decode();request.session['cw_mfa_pending']={'uid':str(user.pk),'security':user.get_session_auth_hash(),'secret':cipher().encrypt(raw).decode(),'at':int(time.time()),'failures':0}
            context.update(secret=encoded,uri='otpauth://totp/CampusWalk:'+str(user.pk)+'?'+urlencode({'secret':encoded,'issuer':'CampusWalk','digits':6,'period':30}));return render(request,'cwic/owner_mfa055d.html',context)
        pending=request.session.get('cw_mfa_pending',{})
        if action!='enroll' or not isinstance(pending,dict) or pending.get('uid')!=str(user.pk) or pending.get('security')!=user.get_session_auth_hash() or not 0<=time.time()-pending.get('at',0)<=300 or pending.get('failures',0)>=5:return HttpResponseForbidden('Restart enrollment.')
        raw=cipher().decrypt(pending['secret'].encode());step=totp_step(raw,code,time.time())
        if step is None:
            pending['failures']+=1;request.session['cw_mfa_pending']=pending
            context.update(secret=base64.b32encode(raw).decode(),error='Invalid authenticator code.');return render(request,'cwic/owner_mfa055d.html',context,status=403)
        with transaction.atomic():
            if current_privilege(user,lock=True) is None:return HttpResponseForbidden('Privilege changed.')
            if OwnerMFA.objects.filter(user=user).exists():return HttpResponseForbidden('MFA already enrolled.')
            recovery=[secrets.token_urlsafe(18) for _ in range(8)]
            row=OwnerMFA.objects.create(user=user,encrypted_secret=pending['secret'],last_step=step,recovery_hashes=[code_hash(user,x) for x in recovery]);audit(user,'trust.owner_mfa_enrolled')
        request.session.pop('cw_mfa_pending',None);stamp(request,row)
        return render(request,'cwic/owner_mfa055d.html',{'enrolled':True,'verified':True,'recovery':recovery})
    if action=='finish_seed':
        pending=request.session.get('cw_mfa_rotate',{})
        with transaction.atomic():
            if current_privilege(user,lock=True) is None:return HttpResponseForbidden('Privilege changed.')
            row=OwnerMFA.objects.select_for_update().filter(pk=row.pk).first()
            if row is None or (row.locked_until and row.locked_until>timezone.now()) or not isinstance(pending,dict) or pending.get('security')!=user.get_session_auth_hash() or not fresh_pending(pending,uid=user.pk,generation=row.generation,now=time.time()):
                request.session.pop('cw_mfa_rotate',None);return HttpResponseForbidden('Restart authenticator replacement.')
            raw=cipher().decrypt(pending['secret'].encode());step=totp_step(raw,code,time.time())
            if step is None:
                pending['failures']+=1;request.session['cw_mfa_rotate']=pending
                return render(request,'cwic/owner_mfa055d.html',{'enrolled':True,'rotating':True,'secret':base64.b32encode(raw).decode(),'error':'New authenticator code was not accepted.'},status=403)
            recovery=[secrets.token_urlsafe(18) for _ in range(8)]
            row.encrypted_secret=pending['secret'];row.last_step=step;row.generation=uuid.uuid4();row.recovery_hashes=[code_hash(user,x) for x in recovery];row.failures=0;row.locked_until=None
            row.save(update_fields=['encrypted_secret','last_step','generation','recovery_hashes','failures','locked_until'])
            audit(user,'trust.owner_mfa_seed_rotated')
        request.session.pop('cw_mfa_rotate',None);stamp(request,row)
        return render(request,'cwic/owner_mfa055d.html',{'enrolled':True,'verified':True,'recovery':recovery})
    if action not in {'verify','rotate_recovery','start_seed'}:return HttpResponseForbidden()
    with transaction.atomic():
        if current_privilege(user,lock=True) is None:return HttpResponseForbidden('Privilege changed.')
        row=OwnerMFA.objects.select_for_update().filter(pk=row.pk,generation=row.generation).first()
        if row is None:return HttpResponseForbidden('MFA changed.')
        if not verify_factor(row,code):context['error']='Verification failed or temporarily locked.';return render(request,'cwic/owner_mfa055d.html',context,status=403)
        audit(user,'trust.owner_mfa_verified')
        if action=='start_seed':
            raw=secrets.token_bytes(20)
            request.session['cw_mfa_rotate']={'uid':str(user.pk),'generation':str(row.generation),'security':user.get_session_auth_hash(),'secret':cipher().encrypt(raw).decode(),'at':int(time.time()),'failures':0}
            return render(request,'cwic/owner_mfa055d.html',{'enrolled':True,'rotating':True,'secret':base64.b32encode(raw).decode()})
        if action=='rotate_recovery':
            recovery=[secrets.token_urlsafe(18) for _ in range(8)]
            row.recovery_hashes=[code_hash(user,x) for x in recovery];row.generation=uuid.uuid4()
            row.save(update_fields=['recovery_hashes','generation']);audit(user,'trust.owner_mfa_recovery_rotated')
    stamp(request,row)
    if action=='rotate_recovery':return render(request,'cwic/owner_mfa055d.html',{'enrolled':True,'verified':True,'recovery':recovery})
    if action=='verify' and user.is_superuser and settings.CW_TRUST_ENABLED and request.GET.get('step_up')=='1':
        return HttpResponseRedirect(resume_url(request.GET.get('incident','')))
    return HttpResponseRedirect('/control/')
