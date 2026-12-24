"""Review-only public Workable published-jobs discovery. No user-provided URLs.

Official Workable public endpoint: www.workable.com/api/accounts/{subdomain}?details=true.
Allowlisted employer identifiers ONLY; no direct database writes or automatic publication.
"""
import json
import re
from urllib.request import Request, urlopen
from urllib.parse import quote, urlsplit

MAX_BYTES = 5_000_000
MAX_JOBS = 500

def endpoint(company):
    if not isinstance(company,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{1,79}",company):
        raise ValueError("Invalid Workable employer account")
    return 'https://www.workable.com/api/accounts/' + quote(company) + '?details=true'

def fetch(company,opener=urlopen):
    if opener is urlopen:
        from campus_gigs.safety036 import Transport
        return json.loads(Transport({'www.workable.com'},budget=3,max_bytes=MAX_BYTES).get(endpoint(company)))
    request=Request(endpoint(company),headers={"Accept":"application/json","User-Agent":"CampusWalkJobDiscovery/0.2 (review only)"})
    with opener(request,timeout=15) as response:data=response.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:raise ValueError('Workable feed exceeds safe size')
    return json.loads(data.decode('utf-8'))

def normalize(source,payload):
    if not isinstance(payload,dict) or not isinstance(payload.get('jobs'),list):
        raise ValueError('Unexpected public Workable feed shape')
    result=[]
    for item in payload['jobs'][:MAX_JOBS]:
        if not isinstance(item,dict) or item.get('state') not in (None,'published'):continue
        job_id=str(item.get('shortcode') or item.get('id') or '')[:160]
        title=str(item.get('title') or '')[:240].strip()
        url=str(item.get('url') or item.get('application_url') or item.get('shortlink') or '')
        parts=urlsplit(url)
        if parts.scheme!='https' or not parts.hostname or not job_id or not title:continue
        if not (parts.hostname=='apply.workable.com' or parts.hostname.endswith('.workable.com')):continue
        loc=item.get('location') or {}
        if not isinstance(loc,dict):loc={}
        location=str(loc.get('location_str') or loc.get('country') or '')[:160]
        result.append({'source':source['name'],'provider':'workable','source_id':job_id,
          'title':title,'employer':source['employer'],'location':location,'description':'',
          '_screening_description':'','workplace_type':str(loc.get('workplace_type') or '').lower(),
          'application_url':url,'paid_confirmed':False,'nigeria_eligible':False,
          'undergraduate_eligible':False,'review_required':True,'reuse_approved':False,'source_link_only':True})
    return result

def collect_approved(config,fetcher=fetch):
    sources=[s for s in config.get('sources',[]) if isinstance(s,dict) and s.get('provider')=='workable' and s.get('approved_for_discovery')]
    if len(sources)>80:raise ValueError('Too many Workable boards')
    out={'candidates':[],'boards_checked':0,'errors':[]}; seen=set()
    for s in sources:
        try:
            company=s['company'];endpoint(company)
            rows=normalize(s,fetcher(company));out['boards_checked']+=1
            for job in rows:
                key=(job['provider'],job['source_id'])
                if key not in seen:seen.add(key);out['candidates'].append(job)
        except (OSError,TimeoutError,ValueError,TypeError,KeyError,json.JSONDecodeError) as e:
            out['errors'].append({'source':str(s.get('name','unknown')),'reason':str(e)[:180]})
    return out
