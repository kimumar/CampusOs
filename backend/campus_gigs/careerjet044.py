"""Prepared user-triggered publisher client; intentionally not used by scheduled ingestion."""
import base64, ipaddress, json
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from .credentials044 import provider_key

ENDPOINT='https://search.api.careerjet.net/v4/query'
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def request_for_search(*,keywords,location,user_ip,user_agent,referer,page=1,key):
    if not ipaddress.ip_address(user_ip).is_global:raise ValueError('Actual public user IP required')
    if not isinstance(user_agent,str) or not user_agent.strip() or len(user_agent)>512 or '\n' in user_agent or '\r' in user_agent:raise ValueError('Actual user agent required')
    p=urlsplit(referer)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.fragment or '\r' in referer or '\n' in referer:raise ValueError('Approved publisher page required')
    if not key or not 1<=page<=10:raise ValueError('Key and valid page required')
    query=urlencode({'locale_code':'en_NG','keywords':str(keywords)[:200],'location':str(location)[:150],'user_ip':user_ip,'user_agent':user_agent,'page':page,'page_size':30,'sort':'date'})
    return Request(ENDPOINT+'?'+query,headers={'Authorization':'Basic '+base64.b64encode((key+':').encode()).decode(),'Referer':referer,'Accept':'application/json'})

def search(*,keywords,location,user_ip,user_agent,referer,page=1):
    """Caller must confirm approved app and genuine user-triggered request; no background polling."""
    req=request_for_search(keywords=keywords,location=location,user_ip=user_ip,user_agent=user_agent,referer=referer,page=page,key=provider_key('CAREERJET_API_KEY'))
    from cwic.source_admission_r97 import source_admission
    from cwic.bounded_read_r97 import bounded_read
    with source_admission(urlsplit(req.full_url).hostname,check_budget=False) as check:
        from accounts.provider_credit_r94 import reserve
        reserve("careerjet")
        check()
        from cwic.optional_transport_r123 import BoundedHTTPSHandler,reserve_request
        reserve_request(check,req)
        with build_opener(ProxyHandler({}),NoRedirect(),BoundedHTTPSHandler()).open(req,timeout=12) as res:
            body=bounded_read(res,2_000_000,check)
    if len(body)>2_000_000:raise ValueError('Response too large')
    data=json.loads(body)
    if not isinstance(data,dict) or data.get('type') not in ('JOBS','LOCATIONS'):raise ValueError('Unexpected Careerjet response')
    return data
