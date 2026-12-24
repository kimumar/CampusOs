"""Device challenge protocol: legacy Ed25519 or native P-256. Key type is not attestation."""
import hashlib, re
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives import hashes
from cryptography.exceptions import InvalidSignature
from .signing import unb64, b64

def parse_public(public):
    if not isinstance(public,str) or len(public)>100:raise ValueError('Invalid device public key')
    if public.startswith('p256:'):
        raw=unb64(public[5:])
        if len(raw)!=65 or raw[0]!=4:raise ValueError('Invalid P-256 public key')
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),raw), b'p256:'+raw
    raw=unb64(public)
    if len(raw)!=32:raise ValueError('Invalid device public key')
    return Ed25519PublicKey.from_public_bytes(raw),raw

def device_id(public):return hashlib.sha256(parse_public(public)[1]).hexdigest()

def challenge_bytes(purpose, challenge, public, binding=''):
    if purpose not in {'login','refresh','link','oauth','unlink','rec_start','rec_finish','integrity','reauth','retire','logout','restore_get'} or not isinstance(challenge,str) or not re.fullmatch('[A-Za-z0-9_-]{43}',challenge):raise ValueError('Invalid challenge')
    if not isinstance(binding,str) or len(binding)>128 or '\n' in binding:raise ValueError('Invalid binding')
    return ('CampusWalk/device/v1\n'+purpose+'\n'+challenge+'\n'+device_id(public)+'\n'+binding).encode('ascii')

def verify_signature(public,signature,message):
    try:
        key,_=parse_public(public);sig=unb64(signature)
        if isinstance(key,ec.EllipticCurvePublicKey):key.verify(sig,message,ec.ECDSA(hashes.SHA256()))
        else:key.verify(sig,message)
    except (ValueError,TypeError,InvalidSignature) as e:raise ValueError('Invalid device proof') from e

def check_proof(public,signature,purpose,challenge,binding=''):
    verify_signature(public,signature,challenge_bytes(purpose,challenge,public,binding))

def token_digest(value):
    if not isinstance(value,str) or not 1<=len(value)<=16384:raise ValueError('Invalid token')
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def request_bytes(method,path,access,body,nonce,stamp):
    if method not in {'GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS'} or not isinstance(path,str) or not path.startswith('/api/') or len(path)>4096 or any(ord(c)<32 or ord(c)>126 for c in path):raise ValueError('Invalid request target')
    if not isinstance(nonce,str) or not re.fullmatch('[A-Za-z0-9_-]{22}',nonce) or not isinstance(stamp,str) or not re.fullmatch('[0-9]{10}',stamp):raise ValueError('Invalid request proof metadata')
    if not isinstance(body,bytes) or len(body)>4*1024*1024:raise ValueError('Request body exceeds proof limit')
    return ('CampusWalk/request/v1\n'+method+'\n'+path+'\n'+token_digest(access)+'\n'+hashlib.sha256(body).hexdigest()+'\n'+nonce+'\n'+stamp).encode('ascii')
