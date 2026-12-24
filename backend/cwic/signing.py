"""Ed25519 offline entitlement envelope shared with the pinned mobile verifier.
A signature is a bounded grant, not evidence of hardware or a trusted wall clock.
"""
import base64, json, re
from datetime import datetime,timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature
from .policy import offline_expiry
FIELDS={'account','device_key_id','scope','issued_at','expires_at','entitlement_version','key_id'}

def canonical(payload):
    return json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')
def b64(raw): return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')
def unb64(text):
    if not isinstance(text,str) or not re.fullmatch('[A-Za-z0-9_-]+',text): raise ValueError('Invalid encoding')
    raw=base64.urlsafe_b64decode(text+'='*(-len(text)%4))
    if b64(raw)!=text: raise ValueError('Noncanonical encoding')
    return raw

def issue(key, *, account, device_key_id, key_id, now, paid_until, scope, entitlement_version, lifetime=False, hours=48):
    if type(hours) is not int or not 1<=hours<=48: raise ValueError("Invalid offline grant duration")
    expiry=offline_expiry(now,paid_until,lifetime=lifetime,hours=hours)
    payload={'account':account,'device_key_id':device_key_id,'scope':sorted(set(scope)),'issued_at':int(now.timestamp()),'expires_at':int(expiry.timestamp()),'entitlement_version':entitlement_version,'key_id':key_id}
    _validate(payload)
    return b64(canonical(payload))+'.'+b64(key.sign(canonical(payload)))

def _validate(p):
    if not isinstance(p,dict) or set(p)!=FIELDS: raise ValueError('Invalid entitlement fields')
    for k in ('account','device_key_id','key_id'):
        if not isinstance(p[k],str) or not 1<=len(p[k])<=160: raise ValueError('Invalid identifier')
    if not isinstance(p['scope'],list) or not p['scope'] or any(not isinstance(s,str) or not 1<=len(s)<=80 for s in p['scope']) or p['scope']!=sorted(set(p['scope'])): raise ValueError('Invalid scope')
    if any(type(p[k]) is not int or p[k]<0 for k in ('issued_at','expires_at','entitlement_version')) or p['entitlement_version']<1 or p['expires_at']<=p['issued_at'] or p['expires_at']-p['issued_at']>172800: raise ValueError('Invalid entitlement time/version')

def verify(token, *, public_keys, account, device_key_id, now, minimum_version, required_scope, expected_version=None):
    if not isinstance(token,str) or len(token)>8192 or not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None or type(minimum_version) is not int or minimum_version<1: raise ValueError('Invalid token, version or clock')
    try:
        body,sig=token.split('.')
        raw=unb64(body);p=json.loads(raw);_validate(p)
        if canonical(p)!=raw: raise ValueError('Noncanonical token')
        public_keys[p['key_id']].verify(unb64(sig),raw)
    except (InvalidSignature,KeyError,ValueError,TypeError,UnicodeError) as e: raise ValueError('Invalid entitlement signature or payload') from e
    if p['account']!=account or p['device_key_id']!=device_key_id or p['entitlement_version']<minimum_version or required_scope not in p['scope'] or (expected_version is not None and (type(expected_version) is not int or p['entitlement_version']!=expected_version)): raise ValueError('Wrong account, device, version or scope')
    if p['expires_at']-p['issued_at']>172800 or not p['issued_at']<=now.timestamp()<p['expires_at']: raise ValueError('Expired or not yet valid')
    return p
