"""Local-only recovery of historical APK metadata from exact reported R51 log."""
import hashlib,json,re
from pathlib import Path
from verify_target05612 import _stable_digest,_no_duplicate_pairs

ROOT=Path(__file__).resolve().parents[1]
MARKER="=== APK signing version and permission compatibility ==="

def reference_from_log(log,package=ROOT):
    package=Path(package); log=Path(log)
    pin=json.loads((package/'handoff/R53_REFERENCE_EVIDENCE_PIN.json').read_text(),object_pairs_hook=_no_duplicate_pairs)
    old=json.loads((package/'handoff/R17_COMPLETED_M08_BASELINE.json').read_text(),object_pairs_hook=_no_duplicate_pairs)
    if pin['schema']!=1 or pin['reference_apk_sha256']!=old['reference_apk_sha256']:
        raise ValueError('Historical reference pin disagreement')
    if not log.is_absolute() or log.name!=Path(pin['relative_log']).name or log.parent.name!=Path(pin['relative_log']).parent.name:
        raise ValueError('Unexpected historical native log identity')
    if _stable_digest(log.parent,log.name)!=pin['log_sha256']:
        raise ValueError('Historical native log fingerprint mismatch')
    raw=log.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=pin['log_sha256']:
        raise ValueError('Historical log changed during read')
    text=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
    if text.count(MARKER)!=1:raise ValueError('Missing or ambiguous APK compatibility stage')
    stage=text.split(MARKER,1)[1]
    match=re.search(r'^EXIT CODE: 0\s*$',stage,re.M)
    if not match:raise ValueError('Historical APK compatibility not successful')
    before=stage[:match.start()].strip()
    data=json.loads(before,object_pairs_hook=_no_duplicate_pairs)
    if data.get('compatible_under_checked_rules') is not True or data.get('production_authorized') is not False or data.get('blockers')!=[]:
        raise ValueError('Historical APK comparison did not pass')
    ref=data['reference']
    from apk_upgrade_check056 import APP_ID,MAX_VERSION,compare
    for item in (ref,data['candidate']):
        if (item.get('application_id')!=APP_ID or item.get('debuggable') is not True or type(item.get('version_code')) is not int or not 1<=item['version_code']<=MAX_VERSION or not re.fullmatch('[0-9a-f]{64}',item.get('signer_sha256','')) or not re.fullmatch('[0-9a-f]{64}',item.get('apk_sha256','')) or not isinstance(item.get('permissions'),list) or any(not isinstance(v,str) or not v for v in item['permissions'])):
            raise ValueError('Invalid historical APK metadata')
    if ref['apk_sha256']!=pin['reference_apk_sha256'] or not compare(ref,data['candidate'],'debug',True)['compatible_under_checked_rules']:
        raise ValueError('Historical APK metadata does not match original identity or compatibility')
    return ref
