"""Bounded, robots-respecting structured career-page collection for approved hosts.
No login, hidden endpoints, arbitrary domains or invented openings. JS-only pages fail closed.
"""
import json,re,hashlib
from html.parser import HTMLParser
from urllib.parse import urlsplit,urljoin,parse_qs,urlunsplit,urlencode
from urllib.robotparser import RobotFileParser
from .feed_adapters035 import fetch,checked_url,item

# Source lead URLs observed on official pages. Automated reuse is NOT inferred.
PUBLIC_ROOTS={
 'jobs.micro1.ai':('https://jobs.micro1.ai/',r'/post/[a-f0-9-]{36}/?'),
 'www.micro1.ai':('https://www.micro1.ai/experts/opportunities',r'/experts/opportunities/[^/]+/?'),
 'work.mercor.com':('https://work.mercor.com/explore',r'/explore/?'),
 'www.oneforma.com':('https://www.oneforma.com/projects/',r'/projects/[A-Za-z0-9][A-Za-z0-9-]{2,100}/?'),
 'app.outlier.ai':('https://app.outlier.ai/opportunities',r'/opportunities/[0-9]{5,20}/?'),
 'www.utest.com':('https://www.utest.com/projects',r'/projects/[A-Za-z0-9_-]+/?'),
 'jobs.telusdigital.com':('https://jobs.telusdigital.com/search/cfm5/ai-community/jobs',r'/(?:job|jobs)/.+'),
}
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.links=[];self.objects=[];self.record=False;self.buf=[];self.title='';self.in_title=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='a' and a.get('href') and len(self.links)<2000:self.links.append(a['href'])
        if tag=='script' and a.get('type','').lower()=='application/ld+json':self.record=True;self.buf=[]
        if tag=='title':self.in_title=True
    def handle_data(self,data):
        if self.record:self.buf.append(data)
        if self.in_title:self.title=(self.title+data)[:240]
    def handle_endtag(self,tag):
        if tag=='script' and self.record:
            try:self.objects.append(json.loads(''.join(self.buf)))
            except (ValueError,RecursionError):pass
            self.record=False;self.buf=[]
        if tag=='title':self.in_title=False

def walk(node,depth=0):
    if depth>12:return
    if isinstance(node,list):
        for x in node:yield from walk(x,depth+1)
    elif isinstance(node,dict):
        typ=node.get('@type',[])
        if typ=='JobPosting' or isinstance(typ,list) and 'JobPosting' in typ:yield node
        if '@graph' in node:yield from walk(node['@graph'],depth+1)
        if 'itemListElement' in node:yield from walk(node['itemListElement'],depth+1)
        if 'item' in node:yield from walk(node['item'],depth+1)

def root_config(url):
    p=checked_url(url)
    if p.hostname not in PUBLIC_ROOTS or PUBLIC_ROOTS[p.hostname][0].rstrip('/')!=url.rstrip('/'):
        raise ValueError('Use an exact supported public platform index')
    return p.hostname

def job_url(url,host):
    try:p=checked_url(url,host)
    except (TypeError,ValueError):return None
    if host not in PUBLIC_ROOTS or not re.fullmatch(PUBLIC_ROOTS[host][1],p.path):return None
    if host in ('jobs.micro1.ai','work.mercor.com','www.oneforma.com','app.outlier.ai','www.utest.com'):
        from .search038 import vacancy_link
        item=vacancy_link(url)
        return item['url'] if item else None
    return urlunsplit(('https',host,p.path.rstrip('/'),'',''))

def normalize(cfg,record,url):
    title=record.get('title');desc=record.get('description');remote=str(record.get('jobLocationType','')).upper()=='TELECOMMUTE'
    if not isinstance(title,str) or not isinstance(desc,str):return None
    requirements=record.get('applicantLocationRequirements',[])
    if isinstance(requirements,dict):requirements=[requirements]
    names=[str(x.get('name','')).strip() for x in requirements if isinstance(x,dict) and x.get('name')] if isinstance(requirements,list) else []
    allowed_names=[x for x in names if x.casefold() in ('nigeria','ng','africa','west africa','worldwide','global')]
    excluded=bool(names and not allowed_names)
    exp=record.get('experienceRequirements',{})
    if isinstance(exp,dict):
        try:
            if int(exp.get('monthsOfExperience',0))>24:return None
        except (TypeError,ValueError):return None
    loc='Remote' if remote else ''
    if names:loc+=' - '+('Nigeria' if any(x.casefold() in ('nigeria','ng') for x in names) else (allowed_names or names)[0])
    # JobPosting salary is explicit employer-provided evidence, not inferred from title.
    salary=record.get('baseSalary')
    if isinstance(salary,dict):
        currency=str(salary.get('currency','')).upper()
        value=salary.get('value',{})
        if isinstance(value,dict):
            values=[value.get(k) for k in ('value','minValue','maxValue')]
            nums=[v for v in values if isinstance(v,(int,float)) and not isinstance(v,bool) and 0<v<1e9]
            unit=str(value.get('unitText','')).upper()
            if nums and currency in ('USD','NGN','EUR','GBP') and unit in ('HOUR','DAY','WEEK','MONTH','YEAR'):
                desc+=' Salary: '+currency+' '+str(nums[0])+' per '+unit.lower()
    if not remote:
        addresses=record.get('jobLocation',[])
        if isinstance(addresses,dict):addresses=[addresses]
        nigeria=[]
        for item0 in addresses if isinstance(addresses,list) else []:
            address=item0.get('address',{}) if isinstance(item0,dict) else {}
            if not isinstance(address,dict):continue
            country=address.get('addressCountry','')
            if isinstance(country,dict):country=country.get('name','')
            if str(country).casefold() in ('ng','nigeria'):
                nigeria.append(', '.join(str(address.get(k,'')) for k in ('addressLocality','addressRegion') if address.get(k)) + ', Nigeria')
        if nigeria:loc=nigeria[0]
    jid=hashlib.sha256(url.encode()).hexdigest()
    row=item(cfg,jid,title,desc,loc,url,'remote' if remote else '',str(record.get('validThrough') or ''))
    row['_geography_excluded']=excluded
    return row

def collect(config,fetcher=fetch):
    cfg=config['sources'][0];host=cfg['host'];root=PUBLIC_ROOTS[host][0];out=[];errors=[];seen=set();attempted=[];closed=[]
    try:
        parser=RobotFileParser();parser.parse(fetcher('https://'+host+'/robots.txt').decode('utf-8','replace').splitlines())
    except Exception as exc:
        # Do not fetch pages without known robots policy.
        return {'candidates':[],'errors':[{'reason':type(exc).__name__}],'boards_checked':0,'attempted_urls':[],'closed_urls':[],'partial':False}
    def page(url):
        if not parser.can_fetch('CampusWalkJobDiscovery',url):raise ValueError('robots.txt disallows requested page')
        result=Page();result.feed(fetcher(url).decode('utf-8','replace'));return result
    urls=[]
    for href in cfg.get('discovered_urls',[]):
        url=job_url(href,host)
        if url and url not in urls:urls.append(url)
    # The directory is optional: explicitly indexed individual URLs are independent.
    # Never retry a denied directory through a different route or bypass robots.
    try:
        index=page(root)
        for href in index.links:
            url=job_url(urljoin(root,href),host)
            if url and url not in urls:urls.append(url)
    except Exception as exc:errors.append({'reason':'directory '+type(exc).__name__})
    # Prefer least recently attempted known URLs. New links are first.
    from datetime import datetime,timezone
    history=cfg.get('attempt_history',{})
    if history or cfg.get('discovered_urls'):
        urls.sort(key=lambda u:(history.get(u,''),u))
    elif urls:
        start=(int(datetime.now(timezone.utc).timestamp())//21600*20)%len(urls)
        urls=urls[start:]+urls[:start]
    for url in urls[:max(1,min(60,cfg.get('detail_limit',20)))]:
        if url in seen:continue
        attempted.append(url)
        try:
            detail=page(url);records=list(walk(detail.objects))
            # Never assign multiple unrelated embedded jobs to one application URL.
            matching=[]
            for record in records:
                declared=record.get('url')
                if declared and job_url(str(declared),host)!=url:continue
                matching.append(record)
            if len(matching)!=1:continue
            data=normalize(cfg,matching[0],url)
            if data:out.append(data);seen.add(url)
        except Exception as exc:
            if str(exc) in ('HTTP 404','HTTP 410'):closed.append(url)
            else:errors.append({'reason':'detail '+type(exc).__name__})
            if 'budget exhausted' in str(exc).lower():break
    if not out and not errors and not closed:errors.append({'reason':'No structured vacancy evidence exposed'})
    return {'candidates':out,'errors':errors,'boards_checked':1 if out or closed else 0,'attempted_urls':attempted,'closed_urls':closed,'partial':bool(errors and (out or closed))}
