"""Public API remote-job collector with explicit Nigeria eligibility and source attribution.

Uses first-party published APIs (not scraping); descriptions only live in memory.
"""
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from html import unescape
from .auto_rules import explicitly_excludes_nigeria

MAX_BYTES = 5_000_000
MAX_HIMALAYAS_PAGES = 12
MAX_REMOTE_JOBS = 500


def _text(value, limit=10000):
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]*>', ' ', str(value or '')))).strip()[:limit]


def fetch(url, opener=urlopen):
    host = urlparse(url).hostname
    if not url.startswith('https://') or host not in {'himalayas.app', 'remotive.com'}:
        raise ValueError('Unapproved jobs API host')
    if opener is urlopen:
        from campus_gigs.safety036 import Transport
        return json.loads(Transport({'himalayas.app','remotive.com'},budget=3,max_bytes=MAX_BYTES).get(url))
    req = Request(url, headers={'User-Agent':'CampusWalk/1.0 job-discovery (daily limit)','Accept':'application/json'})
    with opener(req, timeout=18) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError('Jobs API response exceeds safety limit')
        return json.loads(body.decode('utf-8'))


def _ng_timezone_ok(offsets):
    if not offsets: return True
    # Nigeria is UTC+1 all year. Unknown timezone values do not establish eligibility.
    accepted = {'+1','1','UTC+1','UTC+01:00','GMT+1','GMT+01:00','+01:00'}
    return any(str(v).strip().upper() in {x.upper() for x in accepted} for v in offsets)


def himalayas_eligible(job):
    locs = job.get('locationRestrictions')
    if not isinstance(locs, list): return False
    if locs and not any(isinstance(v,dict) and (str(v.get('alpha2','')).upper()=='NG' or str(v.get('name','')).lower()=='nigeria') for v in locs):
        return False
    if not _ng_timezone_ok(job.get('timezoneRestrictions')): return False
    # [] means worldwide according to Himalayas API specification.
    return True


def _unavailable(job, now=None):
    now = now or datetime.now(timezone.utc).timestamp()
    deadline = job.get('expiryDate')
    return bool(deadline and float(deadline) < now)


def normalize_himalayas(job):
    if not isinstance(job,dict) or not himalayas_eligible(job) or _unavailable(job): return None
    guid = str(job.get('guid') or '')
    link = str(job.get('applicationLink') or '')
    if not guid or not link.startswith('https://himalayas.app/'):
        return None
    title = _text(job.get('title'),240)
    employer = _text(job.get('companyName'),200)
    if not title or not employer: return None
    sn = ' '.join(job.get('seniority') or [])
    if re.search(r'\b(senior|manager|director|executive|lead)\b',sn,re.I): return None
    if not isinstance(job.get('description'),str): return None
    description = _text(job['description'])
    if explicitly_excludes_nigeria(description, 'Remote, Nigeria eligible'): return None
    # Preserve structured source compensation facts. Do not infer pay from full-time status.
    min_salary = job.get('minSalary')
    max_salary = job.get('maxSalary')
    compensation_confirmed = (isinstance(min_salary,(int,float)) and min_salary>0) or (isinstance(max_salary,(int,float)) and max_salary>0)
    return dict(source='Himalayas Remote Jobs API', source_id=guid[:160],employer=employer,
                title=title,location='Remote, Nigeria eligible',workplace_type='remote',
                application_url=link,description=description,paid_evidence=compensation_confirmed,
                attribution='Himalayas', provider='himalayas')


def normalize_remotive(job):
    if not isinstance(job,dict): return None
    region = _text(job.get('candidate_required_location'),150).lower()
    if not (re.search(r'\b(nigeria|worldwide|anywhere|global|africa)\b', region) and
            not re.search(r'\b(except nigeria|excluding nigeria|not nigeria)\b', region)):
        return None
    link = str(job.get('url') or '')
    if not link.startswith('https://remotive.com/') or not job.get('id'): return None
    title = _text(job.get('title'),240)
    employer = _text(job.get('company_name'),200)
    if not title or not employer: return None
    description = _text(job.get('description'))
    if explicitly_excludes_nigeria(description, region): return None
    return dict(source='Remotive Remote Jobs API', source_id=str(job['id'])[:160],
                employer=employer,title=title,location='Remote, Nigeria eligible',workplace_type='remote',
                application_url=link,description=description,
                paid_evidence=bool(str(job.get('salary') or '').strip()),
                attribution='Remotive',provider='remotive')


def collect_extended(fetcher=fetch, max_pages=MAX_HIMALAYAS_PAGES):
    """At most 12 Himalayas search pages and one Remotive feed request per invocation.

    One failing provider never blocks the other. No candidate descriptions persisted.
    """
    out={'candidates':[],'errors':[],'providers_checked':0,'excluded':[]}
    seen=set()
    def inspect_raw(raw, provider):
        if not isinstance(raw,dict):return
        identifier = raw.get('guid') if provider=='himalayas' else raw.get('id')
        if identifier is None or not str(identifier).strip():return
        description=_text(raw.get('description'))
        location=_text(raw.get('candidate_required_location')) if provider=='remotive' else ''
        if explicitly_excludes_nigeria(description,location):
            source='Himalayas Remote Jobs API' if provider=='himalayas' else 'Remotive Remote Jobs API'
            out['excluded'].append({'source':source,'source_id':str(identifier)[:160]})
    def add(item):
        if not item:return
        key=(item['source'],item['source_id'])
        if key not in seen:
            out['candidates'].append(item);seen.add(key)
    out['providers_checked'] += 1
    try:
        # Country query includes worldwide postings according to official API search rules.
        for page in range(1,min(max_pages,MAX_HIMALAYAS_PAGES)+1):
            url='https://himalayas.app/jobs/api/search?'+urlencode({'country':'NG','sort':'recent','page':page})
            body=fetcher(url)
            jobs=body.get('jobs',[])
            if not isinstance(jobs,list):raise ValueError('Invalid Himalayas jobs response')
            for job in jobs:
                inspect_raw(job,'himalayas')
                add(normalize_himalayas(job))
            if not jobs: break
            time.sleep(0.1)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        out['errors'].append({'source':'Himalayas','reason':str(exc)[:240]})
    out['providers_checked'] += 1
    try:
        body=fetcher('https://remotive.com/api/remote-jobs?limit='+str(MAX_REMOTE_JOBS))
        jobs=body.get('jobs',[])
        if not isinstance(jobs,list):raise ValueError('Invalid Remotive jobs response')
        for job in jobs[:MAX_REMOTE_JOBS]:
            inspect_raw(job,'remotive')
            add(normalize_remotive(job))
    except (OSError,ValueError,TypeError,KeyError) as exc:
        out['errors'].append({'source':'Remotive','reason':str(exc)[:240]})
    return out
