"""Optional search-API assisted discovery, disabled unless owner explicitly configures terms and cost."""
import json,os,re
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,build_opener,ProxyHandler
from .feed_adapters035 import NoRedirect
from .source_registry035 import register_leads
QUERIES=(('greenhouse','boards.greenhouse.io'),('greenhouse','job-boards.greenhouse.io'),('lever','jobs.lever.co'),('ashby','jobs.ashbyhq.com'),('smartrecruiters','jobs.smartrecruiters.com'),('workable','apply.workable.com'),('recruitee','recruitee.com'),('personio','jobs.personio.de'),('personio','jobs.personio.com'))

def candidate(url,provider,domain):
    p=urlsplit(url)
    if p.scheme!='https' or p.username or p.password or p.port:return None
    if provider in ('recruitee','personio'):
        if not p.hostname or not p.hostname.endswith('.'+domain):return None
        token=p.hostname.split('.')[0];root='https://'+p.hostname
    else:
        if p.hostname!=domain:return None
        token=p.path.strip('/').split('/')[0];root='https://'+domain+'/'+token
    if not re.fullmatch(r'[a-zA-Z0-9_-]{2,80}',token) or token.lower() in {'job','jobs','search','careers','j','apply','login'}:return None
    return {'provider':provider,'name':f'{token} ({provider} lead)','base_url':root}

def discover():
    key=os.environ.get('BRAVE_SEARCH_API_KEY','')
    if os.environ.get('CAMPUS_WALK_APPROVED_SEARCH','0')!='1' or not key:return {'skipped':'No approved search integration configured'}
    rows=[]
    # At most seven requests per weekly run; no scraping of search result HTML.
    for provider,domain in QUERIES:
        query=f'site:{domain} remote junior internship graduate jobs Nigeria Africa worldwide'
        req=Request('https://api.search.brave.com/res/v1/web/search?'+urlencode({'q':query,'count':20}),headers={'Accept':'application/json','X-Subscription-Token':key})
        from cwic.source_admission_r97 import source_admission
        from cwic.bounded_read_r97 import bounded_read
        with source_admission(urlsplit(req.full_url).hostname) as check:
            from accounts.provider_credit_r94 import reserve
            reserve("brave")
            from cwic.optional_transport_r123 import BoundedHTTPSHandler,reserve_request
            reserve_request(check,req)
            with build_opener(ProxyHandler({}),NoRedirect(),BoundedHTTPSHandler()).open(req,timeout=15) as res:
                raw=bounded_read(res,2_000_000,check)
        if len(raw)>2_000_000:raise ValueError('Search response too large')
        for result in json.loads(raw).get('web',{}).get('results',[]):
            try:row=candidate(result.get('url',''),provider,domain)
            except (TypeError,ValueError):continue
            if row:rows.append(row)
    return register_leads(rows,False)
