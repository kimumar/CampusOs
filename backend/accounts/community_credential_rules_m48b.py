"""Training-only credential rules; public verification never authenticates a person's identity."""
import hashlib,json,re
from .community_training_rules_m48b import VERSION,MODULES,digest

PUBLIC_CONSENT='Share an opaque verification link. Anyone with the link can view the record reference, institution, curriculum version, issue date and validity. Your name, email, answers and scores are not published. Disable sharing to invalidate the link.'
CONSENT_DIGEST=hashlib.sha256(PUBLIC_CONSENT.encode()).hexdigest()

def curriculum_digest():
    return hashlib.sha256(json.dumps([VERSION,[(m,digest(m)) for m in MODULES]],separators=(',',':')).encode()).hexdigest()

def completed_snapshot(records):
    """Validate server-sourced rows; exact current versions, no forged/duplicate evidence."""
    by={}
    for r in records:
        key=r['module']
        if key not in MODULES or key in by or r['content_sha256']!=digest(key) or type(r['last_score']) is not int or r['last_score']!=3 or not r['completed_at']:
            raise ValueError('Exact verified current training completion required')
        by[key]={'id':key,'title':MODULES[key][0],'content_sha256':r['content_sha256'],'completed_at':r['completed_at']}
    if set(by)!=set(MODULES):raise ValueError('Complete all current training modules first')
    return [by[k] for k in MODULES]

def valid_token(value):
    return isinstance(value,str) and re.fullmatch(r'[0-9a-f]{48}',value) is not None

def check_share(enabled,consent_sha256,revoked,revision,expected_revision):
    if type(enabled) is not bool or type(expected_revision) is not int or expected_revision!=revision:raise ValueError('Record changed; refresh')
    if enabled and (revoked or consent_sha256!=CONSENT_DIGEST):raise ValueError('Current consent and valid record required')
    if not enabled and consent_sha256!='':raise ValueError('Unexpected consent on disable')
    return enabled


def recognition_badge(version, curriculum_sha256, modules, revoked):
    """Private display projection of owner-issued evidence, never an award/payment."""
    if revoked is not False or version!=VERSION or curriculum_sha256!=curriculum_digest() or type(modules) is not list or len(modules)!=len(MODULES):
        return None
    seen=set()
    for row in modules:
        if type(row) is not dict or set(row)!={'id','title','content_sha256','completed_at'}:
            return None
        key=row['id']
        if type(key) is not str or key not in MODULES or key in seen or row['title']!=MODULES[key][0] or row['content_sha256']!=digest(key) or type(row['completed_at']) is not str or not row['completed_at']:
            return None
        seen.add(key)
    if seen!=set(MODULES):return None
    return 'Owner-reviewed current ambassador training'


MODULE_RECORD_VERSION='AMB1-module-v1'

def module_snapshot(records,module):
    if not isinstance(module,str) or module not in MODULES:raise ValueError('Select one current module')
    rows=list(records)
    if len(rows)!=1:raise ValueError('Exactly one verified module required')
    r=rows[0]
    if r['module']!=module or r['content_sha256']!=digest(module) or type(r['last_score']) is not int or r['last_score']!=3 or not r['completed_at']:raise ValueError('Exact verified current module required')
    return [{'id':module,'title':MODULES[module][0],'content_sha256':r['content_sha256'],'completed_at':r['completed_at']}]

def module_digest(module):
    return hashlib.sha256(json.dumps([MODULE_RECORD_VERSION,module,digest(module)],separators=(',',':')).encode()).hexdigest()
