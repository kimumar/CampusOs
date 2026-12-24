"""Bounded public auth inputs; no credentials stored in throttling keys."""
from urllib.parse import urlsplit
import hashlib
import hmac

def email_value(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 254:
        return ''
    value = value.strip().lower()
    if not valid_utf8(value) or len(value)>254:return ''
    return value if value and '@' in value and not any(c.isspace() or ord(c)<32 or ord(c)==127 for c in value) else ''

def valid_utf8(value):
    try:
        value.encode('utf-8')
    except (UnicodeError, AttributeError):
        return False
    return True

def password_value(value):
    return isinstance(value, str) and 0 < len(value) <= 1024 and valid_utf8(value)

def token_value(value):
    return isinstance(value, str) and 0 < len(value) <= 256 and value.isascii() and all(c.isalnum() or c in "_-" for c in value)

def public_origin(value, debug=False):
    if not isinstance(value, str) or any(c.isspace() or ord(c)<32 or ord(c)==127 for c in value) or '\\' in value:
        raise ValueError('Invalid password reset origin')
    p = urlsplit(value)
    if p.scheme not in (('http', 'https') if debug else ('https',)) or not p.hostname or p.username is not None or p.password is not None or p.path not in ('', '/') or p.query or p.fragment:
        raise ValueError('Invalid password reset origin')
    _ = p.port
    return value.rstrip('/')


def verification_code_value(value):
    return isinstance(value,str) and len(value)==6 and value.isascii() and value.isdecimal()

def verification_digest(secret, account, email, code):
    if not verification_code_value(code):raise ValueError('Invalid verification code')
    payload=f'{account}:{email.lower()}:{code}'.encode('utf-8')
    return hmac.new(secret.encode('utf-8'),payload,hashlib.sha256).hexdigest()
