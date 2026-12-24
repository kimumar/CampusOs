"""Browser authorization configuration and device-bound proof messages."""
import re
from urllib.parse import urlsplit,urlencode
from .trust_primitives052 import device_id
from .signing import b64
import hashlib
PROVIDERS={'google':('https://accounts.google.com/o/oauth2/v2/auth','oauth2.googleapis.com','/token'), 'apple':('https://appleid.apple.com/auth/authorize','appleid.apple.com','/auth/token')}

def callback_url(origin,provider):
    u=urlsplit(origin)
    if provider not in PROVIDERS or u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443) or u.path not in ('','/') or u.query or u.fragment or any(c.isspace() for c in origin) or '\\' in origin:raise ValueError('Public HTTPS callback origin required')
    return origin.rstrip('/')+'/api/v1/auth/trust/browser/'+provider+'/callback/'

def proof_message(action,provider,nonce,public,poll_digest):
    if action not in ('start','poll') or provider not in PROVIDERS or not re.fullmatch('[A-Za-z0-9_-]{43}',nonce) or not re.fullmatch('[a-f0-9]{64}',poll_digest):raise ValueError('Invalid browser proof')
    return ('CampusWalk/browser/v1\n'+action+'\n'+provider+'\n'+nonce+'\n'+device_id(public)+'\n'+poll_digest).encode('ascii')

def authorize_url(provider,client,redirect,nonce,state,verifier):
    if provider not in PROVIDERS or not client or not re.fullmatch('[A-Za-z0-9_-]{43}',state) or not re.fullmatch('[A-Za-z0-9_-]{43}',nonce):raise ValueError('Invalid authorization request')
    params={'client_id':client,'redirect_uri':redirect,'response_type':'code','scope':'openid email' if provider=='google' else 'email','state':state,'nonce':nonce}
    if provider=='google':params.update(code_challenge=b64(hashlib.sha256(verifier.encode('ascii')).digest()),code_challenge_method='S256',prompt='select_account')
    else:params['response_mode']='form_post'
    return PROVIDERS[provider][0]+'?'+urlencode(params)
