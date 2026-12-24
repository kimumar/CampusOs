"""Search API discovery only. Indexed URLs are not verified jobs or reuse permission."""
import json
import re
from urllib.parse import urlsplit, urlunsplit, parse_qs, urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('Search API redirects are not allowed')

# Exact public recruitment hosts and individual URL shapes observed in official listings.
PLATFORMS = {
    'jobs.micro1.ai': ('micro1', r'/post/[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}/?', 'https://jobs.micro1.ai/'),
    'work.mercor.com': ('Mercor', r'/explore/?', 'https://work.mercor.com/explore'),
    'app.outlier.ai': ('Outlier', r'/opportunities/[0-9]{5,20}/?', 'https://app.outlier.ai/opportunities'),
    'www.utest.com': ('uTest', r'/projects/[A-Za-z0-9_-]{3,120}/?', 'https://www.utest.com/projects'),
    'www.oneforma.com': ('OneForma', r'/projects/[a-zA-Z0-9][a-zA-Z0-9-]{2,100}/?', 'https://www.oneforma.com/projects/'),
}
# URL only. Do not trust indexed snippets as proof of pay, eligibility or current availability.
def vacancy_link(url):
    try:
        p=urlsplit(url)
        if p.scheme!='https' or p.username or p.password or p.port or p.hostname not in PLATFORMS:return None
        name,pattern,root=PLATFORMS[p.hostname]
        if not re.fullmatch(pattern,p.path):return None
        if p.hostname=='work.mercor.com':
            ids=parse_qs(p.query).get('listingId',[])
            if len(ids)!=1 or not re.fullmatch(r'list_[A-Za-z0-9_-]{8,100}',ids[0]):return None
            query=urlencode({'listingId':ids[0]})
        else:query=''
        if p.hostname in ('www.oneforma.com','www.utest.com') and p.path.strip('/').split('/')[-1].lower() in {'type','category','language','domain','apply','register','search','all','open-projects'}:return None
        return {'name':name,'root':root,'url':urlunsplit(('https',p.hostname,p.path.rstrip('/'),query,''))}
    except (ValueError,TypeError,AttributeError):return None

PROVIDERS={'tavily':('TAVILY_API_KEY',24,744),'exa':('EXA_API_KEY',40,1240),'brave':('BRAVE_SEARCH_API_KEY',4,124)}

def request_for(provider,key,query,domain):
    if provider=='tavily':
        return Request('https://api.tavily.com/search',data=json.dumps({'query':query,'search_depth':'basic','max_results':20,**({'include_domains':[domain]} if domain else {}),'include_answer':False,'include_raw_content':False,'auto_parameters':False}).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    if provider=='exa':
        return Request('https://api.exa.ai/search',data=json.dumps({'query':query,'type':'lite','numResults':20,**({'includeDomains':[domain]} if domain else {})}).encode(),headers={'x-api-key':key,'Content-Type':'application/json'},method='POST')
    if provider=='brave':
        return Request('https://api.search.brave.com/res/v1/web/search?'+urlencode({'q':f'site:{domain} {query}' if domain else query,'count':20}),headers={'X-Subscription-Token':key,'Accept':'application/json'})
    raise ValueError('Unsupported provider')

def results(provider,body):
    if len(body)>2_000_000:raise ValueError('Oversized search response')
    obj=json.loads(body)
    rows=obj.get('web',{}).get('results',[]) if provider=='brave' else obj.get('results',[])
    if not isinstance(rows,list):raise ValueError('Invalid result list')
    return [(r['url'],str(r.get('title') or '')[:240]) for r in rows[:20] if isinstance(r,dict) and isinstance(r.get('url'),str)]

def search(provider,key,query,domain):
    req=request_for(provider,key,query,domain)
    from cwic.source_admission_r97 import source_admission
    from cwic.bounded_read_r97 import bounded_read
    with source_admission(urlsplit(req.full_url).hostname,check_budget=False) as check:
        from accounts.provider_credit_r94 import reserve
        reserve(provider)
        check()
        from cwic.optional_transport_r123 import BoundedHTTPSHandler,reserve_request
        reserve_request(check,req)
        with build_opener(ProxyHandler({}),NoRedirect(),BoundedHTTPSHandler()).open(req,timeout=12) as res:
            raw=bounded_read(res,2_000_000,check)
    return results(provider,raw)
