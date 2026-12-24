"""Approved official career feeds. Public access is not permission for reuse."""
import hashlib, json, re
from urllib.parse import urlsplit, urljoin
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from xml.etree import ElementTree as ET
from html.parser import HTMLParser
from .discovery.collector import plain

MAX_BYTES=6_000_000
MAX_JOBS=1000
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('Redirect requires renewed source approval')

def checked_url(url, host=None):
    p=urlsplit(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.port or (host and p.hostname!=host):
        raise ValueError('Invalid approved HTTPS URL')
    return p

def fetch(url):
    checked_url(url)
    req=Request(url,headers={'User-Agent':'CampusWalkJobDiscovery/1.0 (approved read-only feed)','Accept':'application/json, application/xml, text/html'})
    from cwic.source_admission_r97 import source_admission
    from cwic.bounded_read_r97 import bounded_read
    with source_admission(urlsplit(req.full_url).hostname) as check:
        from cwic.optional_transport_r123 import BoundedHTTPSHandler,reserve_request
        reserve_request(check,req)
        with build_opener(ProxyHandler({}),NoRedirect(),BoundedHTTPSHandler()).open(req,timeout=12) as res:
            data=bounded_read(res,MAX_BYTES,check)
    if len(data)>MAX_BYTES:raise ValueError('Feed exceeds safety limit')
    return data

def root_config(provider, url):
    p=checked_url(url)
    if p.path not in ('','/') or p.query or p.fragment:raise ValueError('Enter the exact employer board root')
    host=p.hostname
    patterns={'recruitee':r'[a-z0-9-]+\.recruitee\.com','personio':r'[a-z0-9-]+\.jobs\.personio\.(?:de|com)'}
    if not re.fullmatch(patterns[provider],host):raise ValueError('Official employer board hostname required')
    return host

def item(cfg,jid,title,description,location,url,workplace='',deadline=''):
    p=checked_url(url,cfg['host'])
    if not p.path.strip('/') or not jid or not title:raise ValueError('Individual vacancy required')
    return {'source':cfg['name'],'employer':cfg['employer'],'source_id':str(jid)[:160],'title':plain(title,240),'location':plain(location,160),'_screening_description':plain(description,10000),'application_url':url,'workplace_type':workplace,'deadline':deadline}

def recruitee(cfg, data):
    raw=json.loads(data)
    rows=raw.get('offers') if isinstance(raw,dict) else None
    if not isinstance(rows,list) or len(rows)>MAX_JOBS:raise ValueError('Unexpected or oversized Recruitee offer list')
    result=[]
    for r in rows:
        if not isinstance(r,dict) or r.get('is_talent_pool') or r.get('kind')=='talent_pool' or r.get('status') in ('closed','archived','draft'):continue
        url=r.get('careers_url')
        if not url:continue
        try:
            result.append(item(cfg,r.get('id') or r.get('slug'),r.get('title'),str(r.get('description') or '')+' '+str(r.get('requirements','') or ''),r.get('location') or ', '.join(str(r.get(k) or '') for k in ('city','country')),url,'remote' if r.get('remote') is True else ''))
        except (TypeError,ValueError):continue
    return result

def personio(cfg,data):
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():raise ValueError('Unsafe XML declaration')
    root=ET.fromstring(data)
    if root.tag!='workzag-jobs':raise ValueError('Unexpected Personio XML root')
    rows=root.findall('position')
    if len(rows)>MAX_JOBS:raise ValueError('Oversized Personio feed')
    out=[]
    for r in rows:
        jid=r.findtext('id','');title=r.findtext('name','')
        if not re.fullmatch(r'\d+',jid) or not title:continue
        description=' '.join(v.text or '' for v in r.findall('jobDescriptions/jobDescription/value'))
        office=' '.join([r.findtext('office','')]+[v.text or '' for v in r.findall('additionalOffices/office')])
        out.append(item(cfg,jid,title,description+' '+r.findtext('yearsOfExperience','')+' '+r.findtext('seniority',''),office,'https://'+cfg['host']+'/job/'+jid))
    return out

def collect(config, fetcher=fetch):
    cfg=config['sources'][0]; host=cfg['host']; provider=cfg['provider']
    url='https://'+host+('/api/offers/' if provider=='recruitee' else '/xml?language=en')
    try:
        data=fetcher(url); candidates=(recruitee if provider=='recruitee' else personio)(cfg,data)
        return {'candidates':candidates,'errors':[],'boards_checked':1}
    except Exception as exc:
        from .safety036 import FetchError
        if isinstance(exc,FetchError):raise
        return {'candidates':[],'errors':[{'reason':type(exc).__name__}],'boards_checked':0}
