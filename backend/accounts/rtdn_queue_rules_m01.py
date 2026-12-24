"""Bounded retry and encrypted token storage for the sandbox RTDN inbox."""
from datetime import timedelta
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from .commerce_rules_m01 import token_digest

MAX_ATTEMPTS = 8
LEASE = timedelta(minutes=5)


def event_key(subscription, message_id):
    if not isinstance(subscription,str) or not subscription or not isinstance(message_id,str) or not message_id or len(message_id)>120:
        raise ValueError('Invalid event identity')
    return hashlib.sha256((subscription+'\0'+message_id).encode()).hexdigest()


def seal(key,token):
    token_digest(token)
    try:return Fernet(key.encode('ascii')).encrypt(token.encode('ascii')).decode('ascii')
    except (ValueError,TypeError,AttributeError,UnicodeError):raise ValueError('Invalid RTDN encryption configuration') from None


def unseal(key,ciphertext,expected_digest):
    try:token=Fernet(key.encode('ascii')).decrypt(ciphertext.encode('ascii')).decode('ascii')
    except (InvalidToken,ValueError,TypeError,AttributeError,UnicodeError):raise ValueError('RTDN token unavailable') from None
    if token_digest(token)!=expected_digest:raise ValueError('RTDN token identity mismatch')
    return token


def retry_delay(attempt):
    if type(attempt) is not int or not 1<=attempt<=MAX_ATTEMPTS:raise ValueError('Invalid attempt')
    return timedelta(seconds=min(3600,60*2**(attempt-1)))
