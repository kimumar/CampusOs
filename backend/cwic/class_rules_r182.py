"""Class link token and explicit confirmation contract; no identity mutation."""
import hashlib,re
TOKEN=re.compile(r'[A-Za-z0-9_-]{43}\Z')
MAX_USES=250
MAX_DAYS=7

def token_digest(value):
    if type(value) is not str or not TOKEN.fullmatch(value):raise ValueError('Invalid invitation')
    return hashlib.sha256(value.encode('ascii')).hexdigest()

def join_allowed(existing, target, confirmed):
    if confirmed is not True:raise ValueError('Explicit confirmation required')
    if existing is not None and existing!=target:raise ValueError('Leave your current class group before joining another')
    return existing is None

# The preview receipt binds the displayed audience and actor to a short-lived
# server signature. The raw invitation never needs to appear in the receipt.
import hmac,json,secrets
REVIEW_TTL=300
REVIEW=re.compile(r'[0-9]{1,12}\.[a-f0-9]{32}\.[a-f0-9]{64}\Z')

def _review_signature(secret,revision,expiry,nonce):
    if type(secret) is not str or len(secret)<32:raise ValueError('Preview signing key unavailable')
    if type(revision) is not dict:raise ValueError('Invalid invitation revision')
    payload=json.dumps({'revision':revision,'expiry':expiry,'nonce':nonce},sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
    return hmac.new(secret.encode(),b'campuswalk.class.preview.r185\0'+payload,hashlib.sha256).hexdigest()

def issue_review(secret,revision,now):
    if type(now) is not int or now<0:raise ValueError('Invalid review clock')
    expiry=now+REVIEW_TTL
    nonce=secrets.token_hex(16)
    return f'{expiry}.{nonce}.{_review_signature(secret,revision,expiry,nonce)}'

def verify_review(secret,revision,now,receipt):
    if type(now) is not int or now<0 or type(receipt) is not str or not REVIEW.fullmatch(receipt):raise ValueError('Review the invitation first')
    exp,nonce,signature=receipt.split('.');expiry=int(exp)
    if not now<expiry<=now+REVIEW_TTL or not hmac.compare_digest(signature,_review_signature(secret,revision,expiry,nonce)):
        raise ValueError('Invitation review expired or changed; review again')
    return True
