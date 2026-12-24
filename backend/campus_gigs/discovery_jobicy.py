"""Jobicy official public API: bounded and country-safe remote opportunity discovery."""
import json
from html import unescape
import re
from urllib.request import Request, urlopen
from urllib.parse import urlparse, urlencode
from .auto_rules import explicitly_excludes_nigeria

MAX_RESPONSE_BYTES = 5_000_000
MAX_PAGES = 4

def _plain(content):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>"," ",str(content or '')))).strip()[:10000]

def fetch(url,opener=urlopen):
    parsed=urlparse(url)
    if parsed.scheme!='https' or parsed.hostname!='jobicy.com' or parsed.path!='/api/jobs':
        raise ValueError('Unapproved Jobicy endpoint')
    if opener is urlopen:
        from campus_gigs.safety036 import Transport
        return json.loads(Transport({'jobicy.com'},budget=3,max_bytes=MAX_RESPONSE_BYTES).get(url))
    req=Request(url,headers={'User-Agent':'CampusWalk/1.0 job-link-index; contact owner', 'Accept':'application/json'})
    with opener(req,timeout=20) as response:
        data=response.read(MAX_RESPONSE_BYTES+1)
        if len(data)>MAX_RESPONSE_BYTES:raise ValueError('Jobicy response exceeds safety limit')
        return json.loads(data.decode('utf-8'))

def normalize(job):
    if not isinstance(job,dict):return None
    geo=str(job.get('jobGeo') or '').strip()
    # Accept only explicit Nigeria/Africa/Anywhere geography; no guesses from a remote tag.
    if not re.search(r'\b(nigeria|africa|anywhere|worldwide|global)\b',geo,re.I):return None
    description=_plain(job.get('jobDescription'))
    if explicitly_excludes_nigeria(description,geo):return None
    title=_plain(job.get('jobTitle'))[:240];company=_plain(job.get('companyName'))[:200]
    url=str(job.get('url') or '')
    parsed=urlparse(url)
    if parsed.scheme!='https' or parsed.hostname not in {'jobicy.com','www.jobicy.com'}:return None
    if not job.get('id') or not title or not company or not description:return None
    level=str(job.get('jobLevel') or '')
    if re.search(r'\b(senior|director|principal|head|lead|manager)\b',level,re.I):return None
    salary=job.get('salaryMin') or job.get('salaryMax')
    return {'source':'Jobicy Remote Jobs API','source_id':str(job['id'])[:160],
      'title':title,'employer':company,'location':'Remote, Nigeria eligible',
      'workplace_type':'remote','application_url':url,'description':description,
      'paid_evidence':isinstance(salary,(int,float)) and salary>0,
      'attribution':'Jobicy','provider':'jobicy'}

def collect(fetcher=fetch,max_pages=MAX_PAGES):
    results={'candidates':[],'excluded':[],'errors':[]}
    seen=set();cursor=None
    for _ in range(min(max_pages,MAX_PAGES)):
        params={'count':200}
        if cursor:params['cursor']=cursor
        try:
            response=fetcher('https://jobicy.com/api/jobs?'+urlencode(params))
            if not isinstance(response,dict):raise ValueError('Invalid Jobicy response')
            if response.get('success') is False:raise ValueError('Jobicy upstream error')
            jobs=response.get('jobs',[])
            if not isinstance(jobs,list):raise ValueError('Invalid Jobicy jobs')
            for raw in jobs:
                if not isinstance(raw,dict):continue
                geo=str(raw.get('jobGeo') or '')
                desc=_plain(raw.get('jobDescription'))
                if explicitly_excludes_nigeria(desc,geo) and raw.get('id'):
                    results['excluded'].append({'source':'Jobicy Remote Jobs API','source_id':str(raw['id'])[:160]})
                obj=normalize(raw)
                if obj and obj['source_id'] not in seen:
                    seen.add(obj['source_id']);results['candidates'].append(obj)
            next_cursor=response.get('nextCursor')
            if not response.get('hasMore') or not next_cursor or not jobs:break
            if next_cursor==cursor:raise ValueError('Repeated cursor')
            cursor=str(next_cursor)
        except (OSError,ValueError,TypeError,KeyError) as exc:
            results['errors'].append(str(exc)[:240]);break
    return results
