"""Pure configuration/encoding guards for Android credential restoration."""
import base64
import re

def b64(raw):
    return base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def decode(raw):
    if not isinstance(raw,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,1024}',raw):
        raise ValueError('Invalid credential identifier')
    data=base64.urlsafe_b64decode(raw+'='*(-len(raw)%4))
    if b64(data)!=raw: raise ValueError('Noncanonical identifier')
    return data


def validate_config(rp, origin, package, *, trusted, proof, enabled):
    if not (trusted and proof and enabled and
            isinstance(rp,str) and re.fullmatch(r'(?=.{1,253}$)[a-z0-9]+(?:[.-][a-z0-9]+)+',rp) and
            isinstance(origin,str) and re.fullmatch(r'android:apk-key-hash:[A-Za-z0-9_-]{43}',origin)):
        return None
    if not isinstance(package,str):return None
    signing=origin.split(':',2)[-1]
    try:
        digest=decode(signing)
        if len(digest)!=32 or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+',package):return None
    except ValueError:return None
    return rp,origin
