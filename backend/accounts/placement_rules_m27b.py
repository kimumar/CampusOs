"""System placement compatibility and deterministic visit rotation; no student traits."""
import hashlib,hmac,re
from uuid import UUID
FEATURES={'student_deals':'connect','campus_life':'connect','events':'connect','challenges':'connect','weekly_report':'academics','daily_missions':'academics','exam_rescue':'academics','home':'academics','smart_notes_overview':'academics','study_prep':'academics','study_review':'academics','assessment_prep':'academics','assessment_review':'academics','notifications_centre':'account','timetable':'academics','courses':'academics','assignments':'academics','cgpa_results':'academics','recall_overview':'academics','mastery_overview':'academics','mistake_overview':'academics','autopilot':'academics','pulse':'pulse','circles_overview':'circles','student_hub':'account','student_finance_overview':'account','career_tools_overview':'account','documents_overview':'account','personal_planner_overview':'account','student_support_overview':'account','profile_overview':'account','advertisement_directory':'connect'}
HOSTS=frozenset(FEATURES)
LISTING_HOSTS={'campus_business':HOSTS-{'events'},'event':HOSTS-{'student_deals'}}
DEFAULT={'daily_limit':20,'advertiser_limit':3,'mode':'contextual','allowlists':{},'media_hour_bytes':32*1024*1024}

def policy(raw):
    if not isinstance(raw,dict) or set(raw)!=set(DEFAULT):raise ValueError('Complete placement policy required')
    if raw['mode'] not in ('contextual','allowlist','hybrid'):raise ValueError('Unknown placement mode')
    for k,lo,hi in [('daily_limit',0,100),('advertiser_limit',0,20),('media_hour_bytes',0,128*1024*1024)]:
        if type(raw[k]) is not int or not lo<=raw[k]<=hi:raise ValueError('Invalid '+k)
    allowed=raw['allowlists']
    if not isinstance(allowed,dict) or set(allowed)-HOSTS:raise ValueError('Protected or unknown screen')
    for host,kinds in allowed.items():
        if not isinstance(kinds,list) or len(kinds)!=len(set(kinds)) or not set(kinds)<= {'campus_business','event','corporate_sponsor','feature_sponsor','challenge'}:raise ValueError('Invalid placement category')
    return {**raw,'allowlists':{k:sorted(v) for k,v in allowed.items()}}


def compatible(data,host,config):
    if host not in HOSTS:return False
    terms=data['terms'];kind=terms['kind'];p=policy(config)
    # Legacy sponsor/competition obligations retain their booked feature binding.
    # Listing/event products never purchase or reserve the individual screen.
    compatible=host in LISTING_HOSTS[kind] if kind in LISTING_HOSTS else kind in ('corporate_sponsor','feature_sponsor','challenge') and terms['placement']==host
    if not compatible:return False
    if p['mode']=='allowlist' and host not in p['allowlists']:return False
    if p['mode']!='contextual' and host in p['allowlists'] and kind not in p['allowlists'][host]:return False
    creative=data.get('creative') or {}
    if any(creative.get(k) for k in ('phone','whatsapp','email','website','cta_url','location','venue')) and creative.get('contact_consent') is not True:return False
    return bool(data.get('title') or data.get('copy') or any(creative.get(k) for k in ('headline','description','image','video','logo')))


def visit_id(value):
    if not isinstance(value,str) or len(value)!=36 or str(UUID(value))!=value:raise ValueError('Canonical screen visit required')
    return value


def token(secret,viewer,visit):
    return hmac.new(secret.encode(),f'm27b-visit:{viewer}:{visit_id(visit)}'.encode(),hashlib.sha256).hexdigest()[:32]


def rank(secret,visit,candidates,recent):
    """Prefer unseen campaigns then least recently served; HMAC breaks equal ranks fairly."""
    last={cid:i for i,cid in enumerate(recent)} # oldest first
    return sorted(candidates,key=lambda cid:(last.get(cid,-1),hmac.new(secret.encode(),f'm27b-rank:{visit}:{cid}'.encode(),hashlib.sha256).digest()))


def advertiser_count(events,partner):
    return sum(e.get('advertiser')==partner for e in events)


def internal_host_allowed(host,config):
    """House creative cannot reopen a disabled/protected placement."""
    p=policy(config)
    return host in HOSTS and (p['mode']!='allowlist' or bool(p['allowlists'].get(host))) and not (p['mode']=='hybrid' and host in p['allowlists'] and not p['allowlists'][host])


def internal_promotion(host,config,*,paid_available,eligible):
    """Static approved creative only; no advertiser token, AI or payment URL."""
    if not internal_host_allowed(host,config):return None
    from cwic.internal_promotions_m25b import fallback_for_placement
    feature=FEATURES[host]
    creative=fallback_for_placement('home' if host=='home' else 'academic_tools' if feature=='academics' else 'campus_life' if feature=='connect' else 'home',paid_campaign_available=paid_available,eligible_for_internal_promotion=eligible)
    if creative is None:return None
    return {'kind':'internal_plus','promotion_id':creative['id'],'title':creative['headline'],'copy':creative['body'],'benefits':list(creative['benefits']),'label':'Campus Walk Plus','placement':host}
