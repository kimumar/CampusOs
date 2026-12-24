"""Explicit entitlement signing key rotation. Never accept keys supplied by clients."""
import json,re
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from .signing import unb64

def keyring(env):
    active=env.get('CW_ENTITLEMENT_KEY_ID','')
    legacy=env.get('CW_ENTITLEMENT_SIGNING_KEY','')
    encoded=env.get('CW_ENTITLEMENT_PRIVATE_KEYS','')
    if not active and not legacy and not encoded:return None
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',active):raise ValueError('Invalid active entitlement key ID')
    if legacy and encoded:raise ValueError('Use either a key ring or legacy key, not both')
    keys=json.loads(encoded) if encoded else {active:legacy}
    if not isinstance(keys,dict) or not 1<=len(keys)<=8 or active not in keys:raise ValueError('Invalid key ring')
    for name,value in keys.items():
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name) or len(unb64(value))!=32:raise ValueError('Invalid entitlement key')
    return active,Ed25519PrivateKey.from_private_bytes(unb64(keys[active]))

def public_ring(encoded):
    keys=json.loads(encoded)
    if not isinstance(keys,dict) or not 1<=len(keys)<=8:raise ValueError('Invalid public key ring')
    if any(not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name) for name in keys):raise ValueError('Invalid key ID')
    return {name:Ed25519PublicKey.from_public_bytes(unb64(value)) for name,value in keys.items()}
