"""Device-bound browser authorization code exchange, no identity tokens in callback URLs.
Opt-in. Configure grouped Apple Services ID and Google web client. Do not enable
until integration tests and provider callback configuration are verified.
"""
import os,json,secrets,hmac,time
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode
from django.conf import settings
from django.db import transaction,IntegrityError
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from rest_framework.decorators import api_view,permission_classes,authentication_classes,throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from accounts.auth_throttles import OAuthThrottle, _IPThrottle
from cryptography.fernet import Fernet
from .models import BrowserIdentityFlow,TrustChallenge
from .trust_primitives052 import verify_signature,device_id,token_digest
from .browser_oidc_rules055f import PROVIDERS,callback_url,proof_message,authorize_url
from .source_fetch051 import PinnedConnection,resolve_public
from .oidc052 import verify_identity

def config(provider):
    if not getattr(settings,'CW_TRUST_ENABLED',False) or os.environ.get('CW_BROWSER_OIDC','0')!='1' or provider not in PROVIDERS:raise ValueError('Browser sign-in unavailable')
    prefix='CW_BROWSER_'+provider.upper()
    client=os.environ[prefix+'_CLIENT_ID'];redirect=callback_url(os.environ['CW_BROWSER_ORIGIN'],provider)
    if client not in [v.strip() for v in os.environ.get('CW_'+provider.upper()+'_CLIENT_IDS','').split(',')]:raise ValueError('Browser client not in allowed audiences')
    return client,redirect,Fernet(os.environ['CW_BROWSER_OIDC_KEY'].encode())

class PollThrottle(_IPThrottle):
    scope='cw_browser_poll'
    rate='80/hour'
    def get_cache_key(self,request,view):
        nonce=request.data.get('nonce','')
        if not isinstance(nonce,str) or len(nonce)!=43:nonce='invalid'
        return self.cache_format%{'scope':self.scope,'ident':token_digest(nonce+':'+self.get_ident(request))}

class PollIPThrottle(_IPThrottle):
    scope='cw_browser_poll_ip'
    rate='1200/hour'
    def get_cache_key(self,request,view):return self.cache_format%{'scope':self.scope,'ident':self.get_ident(request)}

def signed(data,action):
    provider=data.get('provider');nonce=data.get('nonce');public=data.get('public_key');poll=data.get('poll_secret')
    if not isinstance(poll,str) or not 43<=len(poll)<=100:raise ValueError('Invalid poll secret')
    digest=token_digest(poll)
    verify_signature(public,data.get('signature'),proof_message(action,provider,nonce,public,digest))
    return provider,nonce,device_id(public),digest

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([OAuthThrottle])
def start(request):
    try:
        provider,nonce,key,poll=signed(request.data,'start');client,redirect,_=config(provider)
        with transaction.atomic():
            challenge=TrustChallenge.objects.select_for_update().filter(nonce=nonce,key_id=key,purpose__in=('oauth','link','unlink','rec_start','rec_finish','reauth'),used_at__isnull=True,expires_at__gt=timezone.now()).first()
            if not challenge:raise ValueError('Expired browser challenge')
            deadline=timezone.now()+timedelta(minutes=5)
            state=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(48)
            BrowserIdentityFlow.objects.create(nonce=nonce,state=state,provider=provider,key_id=key,poll_digest=poll,verifier=verifier,expires_at=deadline)
            challenge.expires_at=deadline;challenge.save(update_fields=['expires_at'])
        return Response({'url':authorize_url(provider,client,redirect,nonce,state,verifier),'expires_in':300})
    except (ValueError,TypeError,AttributeError,KeyError,IntegrityError):return Response({'detail':'Browser sign-in unavailable or challenge expired.'},status=400)

def exchange(flow,code):
    provider=flow.provider;client,redirect,_=config(provider)
    if not isinstance(code,str) or not 1<=len(code)<=4096:raise ValueError('Invalid code')
    if provider=='google':secret=os.environ['CW_BROWSER_GOOGLE_CLIENT_SECRET']
    else:
        import jwt
        now=int(time.time());secret=jwt.encode({'iss':os.environ['CW_APPLE_TEAM_ID'],'iat':now,'exp':now+300,'aud':'https://appleid.apple.com','sub':client},Path(os.environ['CW_APPLE_SIGNIN_KEY_FILE']).read_bytes(),algorithm='ES256',headers={'kid':os.environ['CW_APPLE_SIGNIN_KEY_ID']})
    body={'client_id':client,'client_secret':secret,'grant_type':'authorization_code','code':code,'redirect_uri':redirect}
    if provider=='google':body['code_verifier']=flow.verifier
    _,host,path=PROVIDERS[provider];conn=PinnedConnection(host,resolve_public(host)[0])
    try:
        conn.request('POST',path,body=urlencode(body),headers={'Content-Type':'application/x-www-form-urlencoded','Accept':'application/json','Accept-Encoding':'identity'})
        r=conn.getresponse();raw=r.read(65537)
        if r.status!=200 or len(raw)>65536:raise ValueError('Code exchange failed')
        token=json.loads(raw)['id_token'];claims=verify_identity(provider,token,flow.nonce)
        if claims.get('aud')!=client:raise ValueError('Wrong browser token audience')
        return token
    finally:conn.close()

@csrf_exempt
@never_cache
@require_http_methods(['GET','POST'])
def callback(request,provider):
    # No browser cookies or Django user session are used; state binds callback to the signed device flow.
    message='Sign-in could not be completed. Return to Campus Walk and try again.';status=400
    try:
        if request.method!=('POST' if provider=='apple' else 'GET'):raise ValueError('Wrong callback method')
        _,_,cipher=config(provider);data=request.POST if provider=='apple' else request.GET
        state=data.get('state','')
        if not isinstance(state,str) or len(state)!=43:raise ValueError('Invalid state')
        with transaction.atomic():
            flow=BrowserIdentityFlow.objects.select_for_update().get(state=state,provider=provider,status='pending',expires_at__gt=timezone.now())
            flow.status='exchanging';flow.save(update_fields=['status'])
        try:
            if data.get('error'):raise ValueError('Provider declined')
            token=exchange(flow,data.get('code'))
            if BrowserIdentityFlow.objects.filter(pk=flow.pk,status='exchanging',expires_at__gt=timezone.now()).update(status='ready',verifier='',encrypted_token=cipher.encrypt(token.encode()).decode())!=1:raise ValueError('Flow expired')
            message='Sign-in verified. Return to the Campus Walk app to finish.';status=200
        except Exception:
            BrowserIdentityFlow.objects.filter(pk=flow.pk,status='exchanging').update(status='failed',verifier='',encrypted_token='')
    except Exception:pass
    response=HttpResponse(message,status=status,content_type='text/plain; charset=utf-8');response['Cache-Control']='no-store';response['Referrer-Policy']='no-referrer';response['Content-Security-Policy']="default-src 'none'; frame-ancestors 'none'";return response

@api_view(['POST'])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([PollThrottle,PollIPThrottle])
def poll(request):
    try:
        provider,nonce,key,digest=signed(request.data,'poll');_,_,cipher=config(provider)
        with transaction.atomic():
            flow=BrowserIdentityFlow.objects.select_for_update().get(nonce=nonce,key_id=key,provider=provider,expires_at__gt=timezone.now())
            if not hmac.compare_digest(flow.poll_digest,digest):raise ValueError('Wrong poll secret')
            if flow.status in ('pending','exchanging'):return Response({'status':'pending'})
            if flow.status!='ready':raise ValueError('Sign-in not available')
            token=cipher.decrypt(flow.encrypted_token.encode()).decode();flow.encrypted_token='';flow.status='consumed';flow.save(update_fields=['encrypted_token','status'])
            response=Response({'status':'ready','identity_token':token});response['Cache-Control']='no-store';return response
    except Exception:return Response({'detail':'Browser sign-in expired or unsuccessful. Try again.'},status=400)
