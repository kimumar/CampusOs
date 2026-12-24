"""Pure trust policy: strict, bounded and testable without a provider account."""
import base64, hashlib, hmac, re, struct, time

def totp(secret, step):
    if not isinstance(secret, bytes) or len(secret)<20 or not 0<=step<2**63:raise ValueError('Invalid TOTP inputs')
    mac=hmac.new(secret,struct.pack('>Q',step),hashlib.sha1).digest()
    off=mac[-1]&15
    return f'{(int.from_bytes(mac[off:off+4],"big")&0x7fffffff)%1000000:06d}'

def totp_step(secret, code, now, last=-1):
    if not isinstance(code,str) or not re.fullmatch(r'[0-9]{6}',code):return None
    step=int(now)//30
    for candidate in (step,step-1,step+1):
        if candidate>last and candidate>=0 and hmac.compare_digest(totp(secret,candidate),code):return candidate
    return None

def binding(nonce, session_id, key_id):
    if not isinstance(nonce,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',nonce):raise ValueError('Invalid nonce')
    if not re.fullmatch(r'[a-f0-9]{64}',key_id):raise ValueError('Invalid device')
    return hashlib.sha256(f'CampusWalk/integrity/v1\n{nonce}\n{session_id}\n{key_id}'.encode('ascii')).digest()

def play_verdict(data, *, package, expected_nonce, certificates, now_ms, minimum_version=1):
    """Input must be decoded by Google's authenticated server API, never the client."""
    if not isinstance(data,dict):raise ValueError('Invalid verdict')
    req=data.get('requestDetails',{});app=data.get('appIntegrity',{});device=data.get('deviceIntegrity',{})
    if not all(isinstance(x,dict) for x in (req,app,device)):raise ValueError('Invalid verdict fields')
    try: stamp=int(req['timestampMillis']);version=int(app['versionCode'])
    except (KeyError,TypeError,ValueError):raise ValueError('Missing verdict metadata')
    certs=app.get('certificateSha256Digest');labels=device.get('deviceRecognitionVerdict')
    if (not package or not certificates or req.get('requestPackageName')!=package or req.get('nonce')!=expected_nonce or abs(now_ms-stamp)>120000 or app.get('appRecognitionVerdict')!='PLAY_RECOGNIZED' or app.get('packageName')!=package or version<minimum_version or not isinstance(certs,list) or not certs or any(not isinstance(c,str) or c not in certificates for c in certs) or not isinstance(labels,list) or 'MEETS_DEVICE_INTEGRITY' not in labels):
        raise ValueError('Integrity requirements not satisfied')
    return {'provider':'play','version':version,'strong':'MEETS_STRONG_INTEGRITY' in labels}

def recovery_digest(secret, user_id, key_id, code):
    return hmac.new(secret.encode(),f'cw/recovery/v1\n{user_id}\n{key_id}\n{code}'.encode(),hashlib.sha256).hexdigest()
