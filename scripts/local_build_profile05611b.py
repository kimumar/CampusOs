"""Resolve the existing local client configuration without exporting server secrets."""
import argparse
import base64
import json
from pathlib import Path
import re
import sys

BOOLS = {'CW_TRUST_CLIENT','CW_NATIVE_DEVICE_KEY','CW_ANDROID_KEY_ATTESTATION','CW_APP_INTEGRITY','CW_REQUEST_PROOF','CW_APPLE_SIGN_IN','CW_BROWSER_GOOGLE','CW_BROWSER_APPLE','SUBSCRIPTION_EXTERNAL_CHECKOUT'}
PUBLIC = BOOLS | {'API_BASE_URL','CW_GOOGLE_SERVER_CLIENT_ID','CW_ENTITLEMENT_KEY_ID','CW_ENTITLEMENT_PUBLIC_KEY','CW_ENTITLEMENT_PUBLIC_KEYS','CW_ENTITLEMENT_MIN_VERSION','CW_FCM_PROJECT_ID','CW_FCM_API_KEY','CW_FCM_SENDER_ID','CW_FCM_ANDROID_APP_ID','CW_FCM_IOS_APP_ID','CW_FCM_IOS_BUNDLE_ID'}
STRICT = {'CW_TRUST_REQUIRED':'CW_TRUST_CLIENT','CW_REQUEST_PROOF_REQUIRED':'CW_REQUEST_PROOF','CW_INTEGRITY_REQUIRED':'CW_APP_INTEGRITY','CW_ANDROID_HARDWARE_REQUIRED':'CW_ANDROID_KEY_ATTESTATION','CW_ANDROID_KEY_ATTESTATION':'CW_ANDROID_KEY_ATTESTATION','CW_INTEGRITY_ENABLED':'CW_APP_INTEGRITY','CW_SUBSCRIPTION_STRICT':'CW_TRUST_CLIENT','CW_SUBSCRIPTION_EXTERNAL_CHECKOUT':'SUBSCRIPTION_EXTERNAL_CHECKOUT'}

class ProfileError(ValueError):
    """Only static, deliberately safe diagnostic messages may be exposed."""

def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def enabled(value):
    return str(value).lower() in ('1','true')

def normalise(defs, env, profile, api, previous_api=None):
    if not isinstance(defs, dict) or set(defs)-PUBLIC:
        raise ProfileError('Unrecognized client define; no private configuration exported')
    out = {}
    for name, value in defs.items():
        if not isinstance(value,(str,int,bool)):
            raise ProfileError('Invalid client define type')
        if name in BOOLS:
            if str(value).lower() not in ('true','false','0','1'):
                raise ProfileError('Invalid client boolean')
            out[name] = 'true' if enabled(value) else 'false'
        else:
            out[name] = str(value)
    if out.get('API_BASE_URL') not in (None,'',api,previous_api):
        raise ProfileError('Existing client API origin differs; refuse silent origin change')
    out['API_BASE_URL'] = api
    if enabled(env.get('CW_TRUST_ENABLED')):
        if out.get('CW_TRUST_CLIENT') != 'true' or out.get('CW_NATIVE_DEVICE_KEY') != 'true':
            raise ProfileError('Existing Trust/native device configuration missing')
        if out.get('CW_ENTITLEMENT_KEY_ID') != profile.get('key_id') or out.get('CW_ENTITLEMENT_PUBLIC_KEY') != profile.get('public_key'):
            raise ProfileError('Existing entitlement public key configuration mismatch')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', out.get('CW_ENTITLEMENT_KEY_ID','')) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',out.get('CW_ENTITLEMENT_PUBLIC_KEY','')):
            raise ProfileError('Invalid entitlement public key')
    for server, client in STRICT.items():
        if enabled(env.get(server)) and out.get(client) != 'true':
            raise ProfileError('Existing security/checkout feature not preserved: '+client)
    return out

def recover(profile):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    env=profile['env']; kid=profile['key_id']; public=profile['public_key']
    if any(enabled(env.get(k)) for k in STRICT if k != 'CW_SUBSCRIPTION_EXTERNAL_CHECKOUT') or env.get('CW_TRUST_DISTRIBUTION','store')!='store':
        raise ProfileError('Strict/attested runtime requires exact original Dart defines')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',kid) or env.get('CW_ENTITLEMENT_KEY_ID')!=kid:
        raise ProfileError('Invalid entitlement key identity')
    legacy=env.get('CW_ENTITLEMENT_SIGNING_KEY',''); ring=env.get('CW_ENTITLEMENT_PRIVATE_KEYS','')
    if legacy and ring: raise ProfileError('Conflicting server keys')
    if ring and len(json.loads(ring)) != 1: raise ProfileError('Rotated keys require original client defines')
    private=json.loads(ring)[kid] if ring else legacy
    key=Ed25519PrivateKey.from_private_bytes(base64.urlsafe_b64decode(private+'='*(-len(private)%4)))
    actual=base64.urlsafe_b64encode(key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)).decode().rstrip('=')
    if actual!=public: raise ProfileError('Entitlement public key mismatch')
    out={'CW_TRUST_CLIENT':'true','CW_NATIVE_DEVICE_KEY':'true','CW_ENTITLEMENT_KEY_ID':kid,'CW_ENTITLEMENT_PUBLIC_KEY':public}
    for name in PUBLIC-{'API_BASE_URL','CW_TRUST_CLIENT','CW_NATIVE_DEVICE_KEY','CW_ENTITLEMENT_KEY_ID','CW_ENTITLEMENT_PUBLIC_KEY','CW_ENTITLEMENT_PUBLIC_KEYS'}:
        if env.get(name): out[name]=env[name]
    if enabled(env.get('CW_SUBSCRIPTION_EXTERNAL_CHECKOUT')): out['SUBSCRIPTION_EXTERNAL_CHECKOUT']='true'
    return out

def read_profile(path, label):
    try:
        data=load(path)
    except (OSError, ValueError, TypeError):
        raise ProfileError(label + ' is missing, unreadable or invalid JSON') from None
    if not isinstance(data, dict):
        raise ProfileError(label + ' must contain a JSON object')
    return data


def prepare(active, root, api, candidates, output, explicit=False, diagnostic=None, previous_ip=None):
    emit = diagnostic or (lambda message: None)
    active=read_profile(active, 'Active runtime descriptor')
    if not all(isinstance(active.get(k),str) and active[k] for k in ('profile','python','launcher')):
        raise ProfileError('Active runtime descriptor lacks profile, interpreter or launcher identity')
    profile=read_profile(active['profile'], 'Referenced runtime profile')
    if not all(isinstance(profile.get(k),str) and profile[k] for k in ('root','db','python','launcher')):
        raise ProfileError('Referenced runtime profile lacks project, database, interpreter or launcher identity')
    env=profile.get('env')
    if not isinstance(env,dict):
        raise ProfileError('Referenced runtime profile lacks its environment mapping')
    root=Path(root).resolve()
    if Path(profile['root']).resolve()!=root:
        raise ProfileError('Runtime project root differs from installer target')
    if Path(profile['db']).resolve()!=root/'backend/local_dev.sqlite3':
        raise ProfileError('Runtime database is not the expected local_dev.sqlite3 path')
    if str(profile.get('port'))!='8000':
        raise ProfileError('Runtime port is not the expected local port 8000')
    if not enabled(env.get('DJANGO_DEBUG')):
        raise ProfileError('Runtime is not an explicitly debug-enabled local profile')
    # R10 top-level database identity is required; a URL override is optional.
    from managed_database_profile_m08 import verify as verify_database_profile, ProfileError as DatabaseProfileError
    try:
        verify_database_profile(profile, root, inherited={})
    except DatabaseProfileError as exc:
        raise ProfileError(str(exc)) from None
    except (OSError, ValueError, TypeError, RuntimeError):
        raise ProfileError('Existing local database profile is inaccessible or invalid') from None
    if not enabled(env.get('CWIC_CANDIDATE_ENABLED')) or not enabled(env.get('CW_TRUST_ENABLED')):
        raise ProfileError('Expected existing CWIC/Trust-enabled local runtime')
    from urllib.parse import urlsplit
    host=urlsplit(api).hostname
    previous_api=None
    if previous_ip is not None:
        from autolan_m08 import planned_profile, local_origin
        try:
            previous_api=local_origin(previous_ip)
            if api!=local_origin(host):raise ValueError('Invalid local origin')
            profile=planned_profile(profile,previous_ip,host)
            env=profile['env']
        except (ValueError,TypeError,KeyError):
            raise ProfileError('AutoLAN rejected the unverified local origin or profile') from None
    hosts={h.strip() for h in str(env.get('DJANGO_ALLOWED_HOSTS','')).split(',')}
    if host not in hosts and '*' not in hosts:
        raise ProfileError('Phone-facing LAN IP is not in existing runtime allowed hosts; reconcile the local runtime before rebuilding')
    if not (root/'backend/local_dev.sqlite3').is_file():
        raise ProfileError('Existing local database missing')
    if Path(active['python']).resolve()!=Path(profile['python']).resolve() or Path(active['launcher']).resolve()!=Path(profile['launcher']).resolve():
        raise ProfileError('Active runtime interpreter/launcher mismatch')
    if not all(isinstance(profile.get(k),str) and profile[k] for k in ('key_id','public_key')):
        raise ProfileError('Runtime profile lacks entitlement key identity or public verification key')
    for index,candidate in enumerate(candidates,1):
        try:
            out=normalise(read_profile(candidate,'Original Dart defines'),env,profile,api,previous_api)
        except ProfileError as exc:
            emit('Original public defines candidate %d rejected: %s' % (index,exc))
        except (OSError,ValueError,KeyError,TypeError) as exc:
            emit('Original public defines candidate %d rejected: invalid configuration structure' % index)
        else:
            emit('Original public defines candidate %d verified' % index)
            break
    else:
        if explicit:
            raise ProfileError('Explicit original client config failed verification; see candidate diagnostic above')
        emit('No original public defines verified; checking supported single-key local recovery')
        try:
            out=normalise(recover(profile),env,profile,api,previous_api)
        except ProfileError:
            raise
        except ImportError:
            raise ProfileError('Local Python cryptography dependency unavailable') from None
        except (ValueError,TypeError,KeyError,AttributeError):
            raise ProfileError('Existing entitlement signing-key material cannot be validated; original public Dart defines required') from None
    Path(output).write_text(json.dumps(out,indent=2),encoding='utf-8')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--active',required=True);p.add_argument('--root',required=True);p.add_argument('--api',required=True);p.add_argument('--output',required=True);p.add_argument('--defines',action='append',default=[]);p.add_argument('--explicit',action='store_true');p.add_argument('--previous-ip');a=p.parse_args()
    try: prepare(a.active,a.root,a.api,a.defines,a.output,a.explicit,diagnostic=print,previous_ip=a.previous_ip)
    except ProfileError as e:
        print('PROFILE CHECK FAILED: '+str(e),file=sys.stderr)
        return 2
    except (ValueError,OSError,KeyError,TypeError,ImportError,AttributeError):
        # Never expose raw profile values, paths or parser exceptions.
        print('PROFILE CHECK FAILED: unexpected local profile structure or inaccessible output; no configuration exported.',file=sys.stderr)
        return 2
    print('Existing local Trust client and public entitlement configuration verified; no server key exported.')
    return 0
if __name__=='__main__':sys.exit(main())
