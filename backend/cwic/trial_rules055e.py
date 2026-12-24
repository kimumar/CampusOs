"""Stable, pseudonymous verified-identity fingerprints. No phone/IP hard bans."""
import hashlib,hmac
from .signing import unb64

def identity_digest(secret,kind,value):
    if not isinstance(secret,bytes) or len(secret)<32 or kind not in ('email','google','apple') or not isinstance(value,str) or not 1<=len(value)<=255:raise ValueError('Invalid trial identity input')
    normalized=value.strip().lower() if kind=='email' else value
    return hmac.new(secret,('CampusWalk/trial/v1\n'+kind+'\n'+normalized).encode('utf-8'),hashlib.sha256).hexdigest()


def trial_keys(env):
    active=unb64(env.get('CW_TRIAL_IDENTITY_KEY',''))
    previous=[unb64(x) for x in env.get('CW_TRIAL_IDENTITY_PREVIOUS_KEYS','').split(',') if x]
    keys=[active]+previous
    if len(keys)>5 or any(len(k)<32 for k in keys) or len(set(keys))!=len(keys):raise ValueError('Invalid trial key overlap')
    return keys
