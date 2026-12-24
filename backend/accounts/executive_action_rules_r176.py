"""Bounded owner proposal rules; no DB or execution on import."""
import json,hashlib
from datetime import datetime
from .university_ad_config_rules_r176 import validate as uad_validate
from .listing_rules_r163 import rate
from .placement_rules_m27b import policy as placement_validate
from .business_rules_m09 import validate as business_validate,integer
from .campaign_rules_r64 import text

SWITCHES=('student_deals','advertisement_directory','paid_delivery','internal_plus')
ACTIONS=('university_ad','listing_rate','listing_commission','placement','availability','business','payments','staff','representative','institution','campaign_review','campaign_draft','notification','support_draft','competition_draft','worker','discovery_retry','ai_transition','internal_promotion','capacity','announcement_moderate','service_notice','registry_refresh','outer_worker','campaign_package','campaign_category','listing_publish','campaign_plan','support_policy')
MAX_BYTES=24000
TTL=300

def canonical(value):
    raw=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
    if len(raw.encode())>MAX_BYTES:raise ValueError('Proposal too large')
    return raw

def digest(value):return hashlib.sha256(canonical(value).encode()).hexdigest()

def boolean_map(raw,keys):
    if type(raw) is not dict or set(raw)!=set(keys) or any(type(v) is not bool for v in raw.values()):raise ValueError('Complete explicit boolean settings required')
    return dict(raw)

def fields(raw,keys):
    if type(raw) is not dict or set(raw)!=set(keys):raise ValueError('Invalid action fields')
    return raw

def validate(action,raw):
    if action not in ACTIONS:raise ValueError('Unsupported action')
    canonical(raw)
    if action=='support_policy':
        from .supervision_rules_r179 import validate as v
        return v(raw)
    if action=='ai_transition':
        from .ai_transition_rules_r177 import validate as v
        return v(raw)
    if action=='internal_promotion':
        from .promotion_config_rules_r177 import validate as v
        return v(raw)
    if action=='capacity':
        from cwic.capacity_rules_m27b import validated
        return validated(raw)
    if action=='registry_refresh':
        from .registry_review_rules_r177 import validate_refresh
        return validate_refresh(raw)
    if action=='service_notice':
        fields(raw,('id','title','body','expires_at','withdraw'))
        import re
        if type(raw['id']) is not str or not re.fullmatch(r'[a-z0-9_-]{1,40}',raw['id']) or type(raw['withdraw']) is not bool:raise ValueError('Invalid service notice')
        timestamp(raw['expires_at'])
        return {**raw,'title':text(raw['title'],120),'body':text(raw['body'],1000)}
    if action=='announcement_moderate':
        fields(raw,('id',));integer(raw['id'],1,2**63-1);return dict(raw)
    if action=='university_ad':return uad_validate(raw)
    if action=='listing_rate':return rate(fields(raw,('amount_kobo','days'))['amount_kobo'],raw['days'])
    if action=='listing_commission':
        fields(raw,('initial_kobo','renewal_kobo','renewal_limit'))
        return {k:integer(v,0,120 if k=='renewal_limit' else 10**9) for k,v in raw.items()}
    if action=='placement':return placement_validate(raw)
    if action=='availability':return boolean_map(raw,SWITCHES)
    if action=='business':return business_validate(raw)
    if action=='payments':
        # Historical three-switch events remain readable; OPay is never implicitly enabled.
        if type(raw) is dict and set(raw)=={'website','paystack','google'}:
            raw={**raw,'opay_sandbox':False}
        return boolean_map(raw,('website','paystack','google','opay_sandbox'))
    if action=='staff':
        from .staff_rules_r176 import validate_grant
        return validate_grant(raw)
    if action=='representative':
        fields(raw,('user_id','unit_id','level','operation','role','expires_at'))
        if raw['operation'] not in ('authorize','suspend','revoke') or raw['role'] not in ('principal','delegate'):raise ValueError('Invalid class representative operation')
        integer(raw['unit_id'],1,2**63-1);text(raw['user_id'],80);text(raw['level'],40)
        timestamp(raw['expires_at']);return dict(raw)
    if action=='institution':
        fields(raw,('id','name','abbreviation','aliases','source','merge_into'))
        integer(raw['id'],1,2**63-1);integer(raw['merge_into'],0,2**63-1);text(raw['name'],200);text(raw['abbreviation'],80)
        if type(raw['aliases']) is not list or len(raw['aliases'])>40:raise ValueError('Invalid aliases')
        for v in raw['aliases']:text(v,200)
        from .listing_rules_r163 import link
        link(raw['source']);return dict(raw)
    if action=='campaign_package':
        from .campaign_rules_r64 import package
        fields(raw,('id','title','kind','placement','amount_kobo','days','frequency','enabled'))
        if type(raw['id']) is not str or (raw['id'] and (len(raw['id'])!=32 or any(c not in '0123456789abcdef' for c in raw['id']))) or type(raw['enabled']) is not bool:raise ValueError('Invalid package identity or availability')
        return {'id':raw['id'],'title':text(raw['title'],120),**package(raw['kind'],raw['placement'],raw['amount_kobo'],raw['days'],raw['frequency']),'enabled':raw['enabled']}
    if action=='campaign_category':
        from .campaign_rules_r64 import PLACEMENTS
        fields(raw,('kind','enabled'))
        if raw['kind'] not in PLACEMENTS or type(raw['enabled']) is not bool:raise ValueError('Invalid category')
        return dict(raw)
    if action=='campaign_plan':
        fields(raw,('draft_id','package_id','starts_at','ends_at','university_ids','university_ad'))
        for k in ('draft_id','package_id'):
            if type(raw[k]) is not str or len(raw[k])!=32 or any(c not in '0123456789abcdef' for c in raw[k]):raise ValueError('Invalid campaign identity')
        if type(raw['university_ad']) is not bool or type(raw['university_ids']) is not list:raise ValueError('Explicit targeting required')
        from .university_ad_pricing_m27a import canonical_ids
        ids=canonical_ids(raw['university_ids']) if raw['university_ids'] else []
        if timestamp(raw['starts_at'])>=timestamp(raw['ends_at']):raise ValueError('Invalid schedule')
        return {**raw,'university_ids':ids}
    if action=='listing_publish':
        fields(raw,('id',))
        if type(raw['id']) is not str or len(raw['id'])!=32 or any(c not in '0123456789abcdef' for c in raw['id']):raise ValueError('Invalid campaign identity')
        return dict(raw)
    if action=='campaign_review':
        fields(raw,('id','decision','agreement_id','contract_digest'))
        text(raw['id'],32);integer(raw['agreement_id'],0,2**63-1)
        if raw['decision'] not in ('approve','reject','pause','resume','close'):raise ValueError('Unsupported review')
        if type(raw['contract_digest']) is not str or len(raw['contract_digest'])>64:raise ValueError('Invalid digest')
        return dict(raw)
    if action=='campaign_draft':
        fields(raw,('partner','id','creative'))
        from .listing_rules_r163 import creative, TEXT_LIMITS
        text(raw['partner'],80)
        if type(raw['id']) is not str or len(raw['id'])>32 or type(raw['creative']) is not dict or set(raw['creative'])-set(TEXT_LIMITS)-{'contact_consent'}:raise ValueError('Invalid draft')
        return {**raw,'creative':creative(raw['creative'])}
    if action=='notification':
        fields(raw,('notices',))
        from .remote_rules_r35 import content_text
        from cwic.notices import NOTICES
        return {'notices':content_text(raw['notices'],NOTICES)}
    if action=='support_draft':
        fields(raw,('ticket','body'));integer(raw['ticket'],1,2**63-1)
        from .support_rules_r180 import message
        return {**raw,'body':message(raw['body'])}
    if action=='competition_draft':
        fields(raw,('title','description','university_id','starts_at','ends_at'))
        integer(raw['university_id'],1,2**63-1);text(raw['title'],120);text(raw['description'],1000)
        if timestamp(raw['starts_at'])>=timestamp(raw['ends_at']):raise ValueError('Invalid competition schedule')
        return dict(raw)
    if action=='outer_worker':
        fields(raw,('worker','operation'))
        if raw['worker'] not in ('daily','weekly','autopilot') or raw['operation'] not in ('start','stop','pause','resume'):raise ValueError('Invalid local worker action')
        return dict(raw)
    if action=='worker':
        fields(raw,('worker','operation'))
        if not isinstance(raw['worker'],str) or not 1<=len(raw['worker'])<=60 or not raw['worker'].isascii() or not raw['worker'].replace('_','').isalnum() or raw['operation'] not in ('start','stop','pause','resume'):raise ValueError('Invalid worker operation')
        return dict(raw)
    if action=='discovery_retry':
        fields(raw,('source_id',));integer(raw['source_id'],1,2**63-1);return dict(raw)
    raise ValueError('Unsupported action')

def timestamp(value):
    if type(value) is not str or len(value)>40:raise ValueError('ISO datetime required')
    d=datetime.fromisoformat(value.replace('Z','+00:00'))
    if d.utcoffset() is None:raise ValueError('Timezone required')
    return d
