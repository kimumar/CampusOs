"""Reuse documented ATS integrations with a bounded transport; generic feeds are opt-in."""
import json
import csv
import io
import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from .safety036 import checked, FetchError

API_HOSTS={'greenhouse':'boards-api.greenhouse.io','lever':'api.lever.co','ashby':'api.ashbyhq.com','workable':'www.workable.com','smartrecruiters':'api.smartrecruiters.com'}

def hosts_for(cfg):
    return {API_HOSTS[cfg['provider']]} if cfg['provider'] in API_HOSTS else {cfg['host']}

def collect(cfg,transport):
    from .discovery import collector, ashby_approved034 as ashby, smartrecruiters_approved034 as smart, workable_approved034 as workable
    from . import feed_adapters035 as feeds, structured035 as structured
    p=cfg['provider']; config={'sources':[cfg]}
    from . import aggregators043a as agg
    if p in agg.PROVIDERS:return agg.fetch_page(cfg,transport)
    if p in ('greenhouse','lever'): return collector.collect(config,fetcher=transport.json)
    if p=='ashby': return ashby.collect_approved(config,fetcher=lambda board:transport.json(ashby.endpoint(board)))
    if p=='smartrecruiters': return smart.collect_approved(config,fetcher=lambda company,offset=0:transport.json(smart.endpoint(company,offset)))
    if p=='workable': return workable.collect_approved(config,fetcher=lambda company:transport.json(workable.endpoint(company)))
    if p in ('recruitee','personio'): return feeds.collect(config,fetcher=transport.public_page)
    if p=='structured':
        from .models import JobCandidate, JobSource, JobOpportunity, MaintenanceRun
        from .search038 import PLATFORMS
        if cfg['host'] in PLATFORMS:
            platform=PLATFORMS[cfg['host']][0]
            sources=JobSource.objects.filter(name=cfg['name'])
            links=list(JobCandidate.objects.filter(source_name='Search lead: '+platform,review_status='search_lead').order_by('pk').values_list('application_url',flat=True)[:10000])
            links.extend(JobOpportunity.objects.filter(source__in=sources,active=True).values_list('application_url',flat=True)[:10000])
            history={}
            for event in MaintenanceRun.objects.filter(task='gigs039_detail_batch',details__source=cfg['name']).order_by('-pk')[:600]:
                for url in event.details.get('urls',[]):history.setdefault(url,event.started_at.isoformat())
            cfg={**cfg,'discovered_urls':list(dict.fromkeys(links)),'attempt_history':history,'detail_limit':max(1,min(60,transport.budget-3))}
        result=structured.collect({'sources':[cfg]},fetcher=lambda url: transport.get(url,200_000) if url.endswith('/robots.txt') else transport.public_page(url))
        if result.get('attempted_urls'):
            from django.utils import timezone
            MaintenanceRun.objects.create(task='gigs039_detail_batch',status='success',finished_at=timezone.now(),details={'source':cfg['name'],'urls':result['attempted_urls'],'closed':len(result.get('closed_urls',[]))})
        return result
    raise ValueError('Unsupported adapter')

# Explicit JSON/RSS contract for employer-supplied feeds. No inferred arbitrary field mapping.
def normalize_feed(data,kind,employer,host):
    if kind in ('csv','jsonl') and (not isinstance(data,bytes) or len(data)>2*1024*1024):raise FetchError('Oversized feed')
    if kind=='csv':
        reader=csv.DictReader(io.StringIO(data.decode('utf-8-sig'),newline=''),strict=True)
        expected=('id','title','application_url','location','description','workplace_type','deadline')
        if tuple(reader.fieldnames or ())!=expected:raise FetchError('Invalid canonical CSV header')
        rows=[]
        for row in reader:
            if len(rows)>=2000 or set(row)!=set(expected) or any(not isinstance(v,str) for v in row.values()):raise FetchError('Invalid or oversized CSV')
            rows.append(row)
    elif kind=='jsonl':
        lines=[line for line in data.decode('utf-8-sig').splitlines() if line.strip()]
        if len(lines)>2000:raise FetchError('Oversized JSONL')
        rows=[json.loads(line) for line in lines]
        if any(not isinstance(row,dict) for row in rows):raise FetchError('Invalid JSONL object')
    elif kind=='json':
        obj=json.loads(data); rows=obj.get('jobs') if isinstance(obj,dict) else None
    elif kind in ('rss','xml'):
        if re.search(br'<!\s*(?:DOCTYPE|ENTITY)',data,re.I):raise FetchError('Unsafe XML')
        root=ET.fromstring(data)
        if root.tag not in ('rss','jobs'):raise FetchError('Unknown XML root')
        rows=[{child.tag:child.text or '' for child in x} for x in root.findall('./channel/item' if root.tag=='rss' else './job')]
    else: raise FetchError('Unknown feed format')
    if not isinstance(rows,list) or len(rows)>2000:raise FetchError('Unexpected or oversized feed')
    out=[]
    for x in rows:
        if not isinstance(x,dict):continue
        jid=str(x.get('id') or x.get('guid') or ''); title=str(x.get('title') or '')
        url=str(x.get('application_url') or x.get('link') or '')
        if not jid or not title or len(jid)>160:continue
        try: p=checked(url,{host})
        except ValueError:continue
        if not p.path.strip('/'):continue
        out.append({'source_id':jid,'title':title[:240],'employer':employer[:200],'application_url':url,'location':str(x.get('location',''))[:160],'_screening_description':str(x.get('description',''))[:10000],'workplace_type':str(x.get('workplace_type','')),'deadline':str(x.get('deadline',''))})
    return out


def collect_authorized_feed(cfg,transport):
    """Explicit employer feed contract: JSON pages contain jobs and optional next HTTPS URL.
    Atom entries use standard Atom tags, with the same factual evidence gates downstream.
    Do not traverse cross-host redirects or infer undisclosed endpoints.
    """
    kind=cfg['provider'];url=cfg['url'];host=cfg['host'];employer=cfg.get('employer',cfg['name'])
    if kind=='atom':
        data=transport.get(url)
        if re.search(br'<!\s*(?:DOCTYPE|ENTITY)',data,re.I):raise FetchError('Unsafe XML')
        root=ET.fromstring(data);ns='{http://www.w3.org/2005/Atom}'
        if root.tag!=ns+'feed':raise FetchError('Invalid Atom root')
        rows=[]
        for entry in root.findall(ns+'entry'):
            link=next((l.get('href','') for l in entry.findall(ns+'link') if l.get('rel','alternate')=='alternate'),'')
            rows.append({'id':entry.findtext(ns+'id',''),'title':entry.findtext(ns+'title',''),'application_url':link,'description':entry.findtext(ns+'content','') or entry.findtext(ns+'summary',''),'location':entry.findtext('location',''),'workplace_type':entry.findtext('workplace_type',''),'deadline':entry.findtext('deadline','')})
        return {'errors':[],'candidates':normalize_feed(json.dumps({'jobs':rows}).encode(),'json',employer,host)}
    if kind=='json_cursor':
        seen=set();out=[]
        for _ in range(20):
            checked(url,{host})
            if url in seen:raise FetchError('Repeated pagination cursor')
            seen.add(url);data=transport.get(url);obj=json.loads(data)
            if not isinstance(obj,dict):raise FetchError('Expected JSON object')
            out.extend(normalize_feed(data,'json',employer,host))
            next_url=obj.get('next')
            if not next_url:return {'errors':[],'candidates':out}
            if not isinstance(next_url,str):raise FetchError('Invalid next URL')
            url=next_url
        raise FetchError('Pagination safety cap reached; feed incomplete')
    return {'errors':[],'candidates':normalize_feed(transport.get(url),kind,employer,host)}
