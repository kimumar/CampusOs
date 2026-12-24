"""Pure checks for the explicitly configured signed Play release build."""
import argparse
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from local_build_profile05611b import PUBLIC, BOOLS, enabled
from urllib.parse import urlsplit

ANDROID='{http://schemas.android.com/apk/res/android}'
PLAY_BOOL={'CW_GOOGLE_LIVE_BILLING','CW_GOOGLE_LICENSE_TEST'}
MIN_PLAY_TARGET=36
MIN_PLAY_BILLING=8
APP_ID='com.example.campusos_mobile'

def strict_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate public build setting')
        result[key]=value
    return result

def validate_defines(values):
    if not isinstance(values,dict) or set(values)-(PUBLIC|PLAY_BOOL):raise ValueError('Only reviewed public Dart defines allowed')
    for k,v in values.items():
        if not isinstance(v,(str,int,bool)):raise ValueError('Invalid public define value')
        if k in (BOOLS|PLAY_BOOL) and str(v).lower() not in ('true','false'):raise ValueError('Boolean defines require literal true or false')
    url=values.get('API_BASE_URL','')
    try:
        u=urlsplit(url)
        if u.scheme!='https' or not u.hostname or '.' not in u.hostname or u.hostname.endswith(('.local','.invalid','.test','.localhost')) or u.username or u.password or u.port not in (None,443) or u.path not in ('','/') or u.query or u.fragment:raise ValueError()
        if not re.fullmatch(r'[A-Za-z0-9.-]{1,253}',u.hostname) or any(not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?',x) for x in u.hostname.split('.')) or u.hostname.rsplit('.',1)[-1].isdigit():raise ValueError()
        import ipaddress
        try: ip=ipaddress.ip_address(u.hostname)
        except ValueError:ip=None
        if ip is not None and not ip.is_global:raise ValueError()
    except (ValueError,TypeError,AttributeError):raise ValueError('Public HTTPS API origin required') from None
    for flag in ('CW_TRUST_CLIENT','CW_NATIVE_DEVICE_KEY','CW_REQUEST_PROOF'):
        if not enabled(values.get(flag)):raise ValueError('Required Trust client flag missing: '+flag)
    if enabled(values.get('CW_GOOGLE_LICENSE_TEST')):raise ValueError('Sandbox billing not authorized for signed Play release')
    if enabled(values.get('SUBSCRIPTION_EXTERNAL_CHECKOUT')):raise ValueError('External payment steering is not authorized for Play build')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',str(values.get('CW_ENTITLEMENT_KEY_ID',''))) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',str(values.get('CW_ENTITLEMENT_PUBLIC_KEY',''))):raise ValueError('Reviewed entitlement public key required')
    return True

def validate_manifest(xml,version):
    root=ET.fromstring(xml)
    app=root.find('application')
    if root.tag!='manifest' or root.get('package')!=APP_ID or root.get(ANDROID+'versionCode')!=str(version):raise ValueError('Application identity or version mismatch')
    if app is None or app.get(ANDROID+'debuggable','false')!='false' or app.get(ANDROID+'usesCleartextTraffic')!='false' or app.get(ANDROID+'allowBackup')!='false':raise ValueError('Unsafe release application flags')
    sdk=root.find('uses-sdk')
    target=sdk.get(ANDROID+'targetSdkVersion','') if sdk is not None else ''
    if not target.isdecimal() or int(target)<MIN_PLAY_TARGET:raise ValueError('Android API 36 or later required')
    meta=[m.get(ANDROID+'value','') for m in app.findall('meta-data') if m.get(ANDROID+'name')=='com.google.android.play.billingclient.version']
    if len(meta)!=1 or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',meta[0]) or int(meta[0].split('.')[0])<MIN_PLAY_BILLING:raise ValueError('Play Billing library 8 or later required in actual manifest')
    return True

def verify_signer(output,expected):
    expected=expected.replace(':','').lower()
    if not re.fullmatch('[0-9a-f]{64}',expected):raise ValueError('Expected upload certificate SHA-256 required')
    matches=re.findall(r'(?im)^\s*SHA256:\s*([0-9a-f:]{64,95})\s*$',output)
    signers=re.findall(r'(?im)^\s*Signer #\d+:',output)
    # keytool prints the leaf before any chain certificates. Reject ambiguous
    # signer sections and malformed or missing leaf fingerprints.
    if len(signers)!=1 or not matches or len(matches[0].replace(':',''))!=64 or matches[0].replace(':','').lower()!=expected:raise ValueError('Upload signer fingerprint or signer count mismatch')
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=('defines','manifest','signer'));p.add_argument('path',type=Path);p.add_argument('--version',type=int);p.add_argument('--expected');a=p.parse_args()
    try:
        raw=a.path.read_text(encoding='utf-8-sig')
        if a.mode=='defines':
            values=json.loads(raw,object_pairs_hook=strict_object);validate_defines(values)
            if not enabled(values.get('CW_GOOGLE_LIVE_BILLING')):raise ValueError('Live Google Play Billing must be enabled in the paid release artifact')
        elif a.mode=='manifest':validate_manifest(raw,a.version)
        else:verify_signer(raw,a.expected or '')
    except (ValueError,TypeError,OSError,ET.ParseError) as exc:
        print('Release artifact check failed: '+type(exc).__name__,file=sys.stderr);return 2
    print('Release artifact check passed; no production authorization');return 0
if __name__=='__main__':raise SystemExit(main())
