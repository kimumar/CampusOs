"""Bounded recovery of the immediately preceding device-proven rotation.
A new nonce and possession of the original operation secret are mandatory.
The successor is encrypted at rest; never persist raw bearer credentials.
No authorization or token expiry is extended by a recovery response.
"""
import base64, hashlib, hmac, re
from cryptography.fernet import Fernet, InvalidToken
from .trust_primitives052 import token_digest

FIELDS=['rotation_previous_digest','rotation_operation_digest','rotation_encrypted_refresh']

def rotation_binding(digest, operation):
    if operation is None:
        return digest
    if not isinstance(operation,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',operation):
        raise ValueError('Invalid rotation operation')
    return token_digest('CampusWalk/refresh-operation/v1:'+digest+':'+operation)

def _cipher(secret, session_id, digest, operation):
    key=hmac.new(secret.encode(),('CampusWalk/refresh-recovery/v1:'+str(session_id)+':'+digest+':'+operation).encode(),hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(key))

def clear(session):
    for field in FIELDS: setattr(session,field,'')
    session.save(update_fields=FIELDS)

def remember(session, digest, operation, successor, secret):
    if operation is None:
        clear(session)
        return
    if not hmac.compare_digest(session.refresh_digest,token_digest(successor)):
        raise ValueError('Successor no longer current')
    session.rotation_previous_digest=digest
    session.rotation_operation_digest=token_digest(operation)
    session.rotation_encrypted_refresh=_cipher(secret,session.pk,digest,operation).encrypt(successor.encode()).decode()
    session.save(update_fields=FIELDS)

def recover(session, digest, operation, secret):
    if operation is None or not hmac.compare_digest(session.rotation_previous_digest,digest) or not hmac.compare_digest(session.rotation_operation_digest,token_digest(operation)):
        return None
    try:
        raw=_cipher(secret,session.pk,digest,operation).decrypt(session.rotation_encrypted_refresh.encode()).decode()
    except (InvalidToken,UnicodeError,ValueError):
        # Matching operation with damaged storage is a recoverable server error,
        # not evidence that the student replayed an unrelated credential.
        raise RuntimeError('Rotation recovery unavailable') from None
    if not hmac.compare_digest(session.refresh_digest,token_digest(raw)):
        raise RuntimeError('Rotation recovery no longer current')
    return raw
