"""Licensed Jooble search. No key = no queries. Never infer Nigerian eligibility from 'remote' alone."""
import json
import os
import re
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.parse import quote, urlparse
from campus_gigs.auto_rules import STATES

# Breadth deliberately includes nontechnical careers across Nigeria.
KEYWORDS = (
    'customer service', 'data entry', 'administrative assistant', 'graduate trainee',
    'research assistant', 'policy research', 'content writer', 'editorial assistant',
    'accounting assistant', 'finance assistant', 'marketing assistant', 'sales associate',
    'operations assistant', 'laboratory assistant', 'teaching assistant', 'tutor',
    'agriculture', 'environmental', 'graphic designer', 'IT support', 'quality assurance',
    'legal assistant', 'public health', 'translation', 'social research',
)
LOCATIONS = ('Nigeria', 'Lagos', 'Abuja', 'Ibadan', 'Port Harcourt', 'Kano', 'Enugu', 'Abeokuta')
MAX_BYTES = 2_000_000

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def request_json(url, payload):
    data=json.dumps(payload).encode('utf-8')
    req=Request(url,data=data,headers={'Content-Type':'application/json','Accept':'application/json', 'User-Agent':'CampusWalk-Jobs/1.0'},method='POST')
    from cwic.source_admission_r97 import source_admission
    from cwic.bounded_read_r97 import bounded_read
    with source_admission(urlparse(req.full_url).hostname,check_budget=False) as check:
        from accounts.provider_credit_r94 import reserve
        reserve("jooble")
        check()
        from cwic.optional_transport_r123 import BoundedHTTPSHandler,reserve_request
        reserve_request(check,req)
        with build_opener(ProxyHandler({}),NoRedirect(),BoundedHTTPSHandler()).open(req,timeout=18) as response:
            data=bounded_read(response,MAX_BYTES,check)
    if len(data)>MAX_BYTES: raise ValueError('Jooble response exceeded safety limit')
    return json.loads(data.decode('utf-8'))

def normalize(raw):
    if not isinstance(raw,dict):return None
    title=str(raw.get('title') or '').strip()[:240]
    link=str(raw.get('link') or '').strip()
    parsed=urlparse(link)
    if not title or parsed.scheme!='https' or not parsed.hostname or len(link)>1200:return None
    location=str(raw.get('location') or '').strip()[:160]
    snippet=re.sub('<[^>]*>',' ',str(raw.get('snippet') or ''))[:9000]
    # Jooble summary may be incomplete. A job without sufficient evidence is HELD, not fabricated.
    remote=bool(re.search(r'\b(remote|work from home|fully remote)\b',location+' '+str(raw.get('type') or ''),re.I))
    has_nigeria=bool(re.search(r'\bnigeria\b',location,re.I))
    state=next((s for s in STATES if re.search(r'\b'+re.escape(s)+r'\b',location,re.I)), '')
    workplace='remote' if remote else ('onsite' if state and has_nigeria and re.search(r'\bon.site\b',snippet,re.I) else '')
    return {'source':'Jooble licensed jobs API', 'source_id':str(raw.get('id') or link)[:160],
      'title':title,'employer':str(raw.get('company') or 'Employer not specified')[:200],
      'location':location,'description':snippet, 'application_url':link, 'workplace_type':workplace,
      'paid_evidence':bool(raw.get('salary')),
      'provider':'jooble'}

def collect(api_key=None, requester=request_json, queries=None, max_pages=1):
    api_key=api_key if api_key is not None else os.environ.get('JOOBLE_API_KEY','').strip()
    if not api_key:return {'candidates':[],'errors':[],'skipped':'JOOBLE_API_KEY not configured','queries':0}
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,160}',api_key):
        return {'candidates':[],'errors':['Invalid Jooble key format'],'skipped':None,'queries':0}
    endpoint='https://jooble.org/api/'+quote(api_key,safe='')
    queries=tuple(queries if queries is not None else ([(k, 'Nigeria') for k in KEYWORDS] + [(KEYWORDS[i % len(KEYWORDS)], state) for i, state in enumerate(STATES)]))
    seen=set();results=[];errors=[];queried=0
    for keyword,location in queries[:80]:
        for page in range(1,min(max_pages,3)+1):
            queried+=1
            try:
                payload=requester(endpoint,{'keywords':keyword,'location':location,'page':str(page)})
                jobs=payload.get('jobs',[]) if isinstance(payload,dict) else []
                if not isinstance(jobs,list):raise ValueError('Invalid jobs payload')
                for raw in jobs[:150]:
                    item=normalize(raw)
                    if item and item['source_id'] not in seen:
                        seen.add(item['source_id']);results.append(item)
                if not jobs:break
            except (OSError,ValueError,TypeError,KeyError) as e:
                errors.append(f'{keyword}/{location}, page {page}: {str(e)[:160]}')
                break
    return {'candidates':results,'errors':errors[:30],'skipped':None,'queries':queried}
