"""Bounded public EU API lane. Only source leads, never direct publication."""
import os
from datetime import timedelta
from django.utils import timezone
from campus_gigs.models import MaintenanceRun
from accounts.worker_run056y import checkpoint,WorkerStop
from .source_fetch051 import PinnedConnection,resolve_public,MAX_BYTES
from .autonomous_opportunities056 import policies,robots_allows
from .career_search_m04 import matching,MAX_PENDING,LEAD_ORIGINS,active_probe_rows,PROBE_PENDING
from .models import OpportunitySource
from .eu_funding_rules_m04 import HOST,ORIGIN,QUERIES,request_parts,leads,next_cursor
TASK='opportunities_eu_public_search_attempt'

def fetch(term,page):
    # Fixed official host; no redirect or browser session. Fail closed on robots.
    if not robots_allows(ORIGIN):raise ValueError('EU endpoint access disallowed')
    path,body,headers=request_parts(term,page)
    from .source_admission_r97 import source_admission
    with source_admission(HOST) as check:
        return _fetch(path,body,headers,check)

def _fetch(path,body,headers,check):
    from .bounded_read_r97 import bounded_read
    c=PinnedConnection(HOST,resolve_public(HOST)[0])
    try:
        from .optional_transport_r123 import reserve_exchange
        reserve_exchange(check,path,headers,body)
        c.request('POST',path,body=body,headers=headers);r=c.getresponse()
        if r.status!=200 or r.getheader('Content-Encoding','identity').lower()!='identity' or 'json' not in r.getheader('Content-Type','').lower():raise ValueError('Unexpected EU API response')
        raw=bounded_read(r,MAX_BYTES,check)
        if len(raw)>MAX_BYTES:raise ValueError('EU response too large')
        return raw
    finally:c.close()

def discover():
    # Default-off until the public API access/reuse and actual response are verified.
    if os.environ.get('CW_OPPORTUNITIES_EU_API','0')!='1':return {'status':'disabled_pending_api_review'}
    now=timezone.now();attempts=MaintenanceRun.objects.filter(task=TASK)
    if attempts.filter(started_at__gte=now-timedelta(hours=6)).exists():return {'status':'rate_limited'}
    last=attempts.filter(status='success').order_by('-pk').first();term,page=QUERIES[0],1
    if last:term,page=next_cursor(last.details['term'],last.details['page'],last.details['more'])
    checkpoint();event=MaintenanceRun.objects.create(task=TASK,details={'term':term,'page':page})
    try:
        rows,more=leads(fetch(term,page),now);grants=policies(now)
        pending=active_probe_rows().count();created=0
        for url,title in rows:
            checkpoint();p=matching(url,grants)
            if not p and pending>=MAX_PENDING:continue
            _,new=OpportunitySource.objects.get_or_create(feed_url=url,defaults={'name':('EU search lead: '+title)[:160],'allowed_hosts':['ec.europa.eu'],'feed_format':'hub','auto_managed':True,'approved':False,'next_due':now,'qualification_due':now,'qualification_reason':'Publisher scope matched; qualification pending' if p else PROBE_PENDING,'lead_origin':ORIGIN})
            created+=int(new);pending+=int(new and not p)
        event.details.update(more=more,leads=len(rows),created=created);event.status='success'
        return dict(event.details,status='success')
    except WorkerStop:
        event.status='failed';event.details['error']='WorkerStop';raise
    except Exception as exc:
        event.status='failed';event.details['error']=type(exc).__name__;raise
    finally:event.finished_at=timezone.now();event.save()


def detail_rows(url,policy):
    if os.environ.get('CW_OPPORTUNITIES_EU_TOPIC_DETAILS','0')!='1':return []
    from .research_adapters_m08 import eu_topic_request,eu_topic_row
    from .autonomous_source_rules056 import in_scope
    try:ident,path=eu_topic_request(url)
    except ValueError:return []
    if not in_scope(url,policy) or not robots_allows(ORIGIN):return []
    now=timezone.now();task='opportunities_eu_topic_detail_attempt'
    if MaintenanceRun.objects.filter(task=task,started_at__gte=now-timedelta(hours=24)).count()>=8:return []
    if MaintenanceRun.objects.filter(task=task,details__identifier=ident,started_at__gte=now-timedelta(days=3)).exists():return []
    checkpoint();event=MaintenanceRun.objects.create(task=task,details={'identifier':ident})
    c=None
    try:
        from .source_admission_r97 import source_admission
        from .bounded_read_r97 import bounded_read
        with source_admission(HOST) as check:
            from .optional_transport_r123 import reserve_exchange
            headers={'Accept':'application/json','Accept-Encoding':'identity','User-Agent':'CampusWalkPublicSource/1'}
            reserve_exchange(check,path,headers)
            c=PinnedConnection(HOST,resolve_public(HOST)[0]);c.request('GET',path,headers=headers);r=c.getresponse()
            if r.status!=200 or r.getheader('Content-Encoding','identity').lower()!='identity' or 'json' not in r.getheader('Content-Type','').lower():raise ValueError('Unexpected EU detail response')
            raw=bounded_read(r,MAX_BYTES,check);c.close();c=None
        rows=eu_topic_row(raw,url,now);event.status='success';event.details['leads']=len(rows);return rows
    except WorkerStop:event.status='failed';raise
    except Exception as exc:event.status='failed';event.details['error']=type(exc).__name__;return []
    finally:
        if c:c.close()
        event.finished_at=timezone.now();event.save()
