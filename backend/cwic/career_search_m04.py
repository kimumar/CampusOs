"""Budgeted cross-engine source leads. No new publisher rights are inferred."""
import os
import hashlib
from collections import Counter
from datetime import timedelta
from urllib.error import HTTPError
from urllib.parse import urlsplit
from django.utils import timezone
from django.db.models import Q
from .opportunity_policy_rules_r82 import EXCLUDED,PROBE_PENDING
from campus_gigs.models import MaintenanceRun,JobCandidate
from campus_gigs.search038 import search,vacancy_link
from campus_gigs.automation_control035 import settings_now
from campus_gigs.discover_boards035 import QUERIES,candidate
from campus_gigs.source_registry035 import register_leads
from accounts.worker_run056y import checkpoint,WorkerStop
from .models import OpportunitySource
from .autonomous_opportunities056 import policies
from .autonomous_source_rules056 import in_scope
from .career_discovery_rules_m04 import DAILY_LIMIT,ROLLING_LIMIT,ORIGIN,plan,search_lead
from .career_ai_r139 import bounded_review_batch,select_opportunity_term
from .opportunity_search_terms_r142 import category_for, refine_query

TASK='career_m04_search_attempt'
MAX_PENDING=500
from .opportunity_targets_m04 import TARGETS,targeted_r80
from .eu_funding_rules_m04 import ORIGIN as EU_ORIGIN
LEAD_ORIGINS=(ORIGIN,EU_ORIGIN)

def seed_targets(grants,now):
    n=0
    for family,name,url,query in TARGETS:
        checkpoint()
        p=matching(url,grants)
        _,created=OpportunitySource.objects.get_or_create(feed_url=url,defaults={'name':name,'allowed_hosts':[urlsplit(url).hostname],'feed_format':'hub','auto_managed':True,'approved':False,'next_due':now,'qualification_due':now,'qualification_reason':'Publisher scope matched; qualification pending' if p else PROBE_PENDING,'lead_origin':ORIGIN})
        n+=int(created)
    return n

def matching(url,grants):
    return next((p for p in grants if p['domain']=='opportunities' and in_scope(url,p)),None)

def safe_host(url):
    try:return urlsplit(url).hostname
    except (ValueError,TypeError):return None

def promote(grants,now):
    # Legacy null deadlines must be rescheduled even when no publisher grant exists.
    waiting=OpportunitySource.objects.filter(auto_managed=True,approved=False,owner_blocked=False,qualification_due__isnull=True)
    n=waiting.update(qualification_due=now,qualification_reason=PROBE_PENDING)
    # Historical generated feed leads were recorded as manual, with no scheduled qualification.
    # Only the old generated provenance marker is migrated; intentionally manual/blocked sources stay untouched.
    n+=OpportunitySource.objects.filter(auto_managed=False,approved=False,owner_blocked=False,name__startswith='Review feed: ',qualification_due__isnull=True).exclude(lead_origin='').update(auto_managed=True,qualification_due=now,qualification_reason=PROBE_PENDING)
    # Newly matched grants can wake automatically excluded sources early.
    excluded=OpportunitySource.objects.filter(auto_managed=True,approved=False,owner_blocked=False,qualification_reason=EXCLUDED+'no applicable published policy')
    cursor=0
    if not grants:return n
    while True:
        checkpoint()
        rows=list(excluded.filter(pk__gt=cursor).order_by('pk').values_list('pk','feed_url')[:200])
        if not rows:break
        cursor=rows[-1][0]
        matched=[pk for pk,url in rows if matching(url,grants)]
        if matched:n+=excluded.filter(pk__in=matched).update(qualification_due=now,qualification_reason='Publisher scope matched; qualification pending')
    return n

def active_probe_rows():
    return OpportunitySource.objects.filter(auto_managed=True,approved=False,owner_blocked=False).exclude(qualification_reason__startswith=EXCLUDED)

def register_probe_leads(leads,origin,now):
    """Bounded child discovery, never parent-to-child permission inheritance."""
    active=active_probe_rows();pending=active.count()
    per_host=Counter(safe_host(url) for url in active.values_list('feed_url',flat=True).iterator(chunk_size=200))
    count=0
    for url,title,fmt in leads[:20]:
        checkpoint();lead=search_lead(url,title)
        if not lead:continue
        url,title,host=lead
        if pending>=MAX_PENDING or per_host[host]>=20:continue
        _,new=OpportunitySource.objects.get_or_create(feed_url=url,defaults={'name':title[:160],'allowed_hosts':[host],'feed_format':fmt,'auto_managed':True,'approved':False,'next_due':now,'qualification_due':now,'qualification_reason':PROBE_PENDING,'lead_origin':origin})
        if new:count+=1;pending+=1;per_host[host]+=1
    return count

@bounded_review_batch
def discover():
    now=timezone.now();today=now.replace(hour=0,minute=0,second=0,microsecond=0)
    grants=policies(now)
    seeded=seed_targets(grants,now)
    stats={'official_targets_seeded':seeded,'promoted':promote(grants,now),'requests':0,'opportunity_leads':0,'job_source_leads':0,'awaiting_permission':0,'policy_probe_leads':0,'failures':0}
    key=os.environ.get('TAVILY_API_KEY','').strip()
    if not key or os.environ.get('CW_CAREER_BROAD_SEARCH','1')!='1':return dict(stats,search='disabled_or_no_key')
    attempts=MaintenanceRun.objects.filter(task=TASK)
    latest=MaintenanceRun.objects.filter(task__in=[TASK,'gigs038_search_attempt'],details__provider='tavily').order_by('-pk').first()
    if latest and latest.status=='failed' and latest.started_at>now-timedelta(hours=24) and latest.details.get('http_status') in (401,402,403,429):return dict(stats,search='provider_backoff')
    # Single scheduled OperationRun lease protects this lane; 2 calls per tick.
    limit=max(0,min(2,DAILY_LIMIT-attempts.filter(started_at__gte=today).count(),ROLLING_LIMIT-attempts.filter(started_at__gte=now-timedelta(days=31)).count()))
    cursor=attempts.count()
    waiting_rows=active_probe_rows()
    pending=waiting_rows.count()
    per_host=Counter(safe_host(url) for url in waiting_rows.values_list('feed_url',flat=True).iterator(chunk_size=200))
    term_considered=False
    for i in range(limit):
        checkpoint()
        lane,query=plan((cursor+i)//2)
        # Some opportunity requests deliberately target reviewed publisher scopes.
        opportunity_grants=[p for p in grants if p['domain']=='opportunities']
        domain=None
        if (cursor+i)%2==1:
            query,domain=targeted_r80((cursor+i)//2)
        elif lane=='opportunities' and (cursor+i)%8==2 and opportunity_grants:
            domain=opportunity_grants[((cursor+i)//4)%len(opportunity_grants)]['host']
        # Reuse one existing broad search slot. Never alter the targeted official
        # host or remove the original Nigeria/eligibility terms. Permission is
        # checked independently on every lead by the existing source workflow.
        refined=False
        if lane=='opportunities' and domain is None and (cursor+i)%2==0 and not term_considered:
            category=category_for(query)
            if category:
                term_considered=True
                from accounts.provider_credit_r94 import available_for_refinement
                def current():
                    return (available_for_refinement('tavily') and os.environ.get('TAVILY_API_KEY','').strip()==key
                            and os.environ.get('CW_CAREER_BROAD_SEARCH','1')=='1')
                alternative=select_opportunity_term(category,current)
                if alternative and current():
                    new_query=refine_query(query,category,alternative)
                    refined=new_query!=query;query=new_query
        event=MaintenanceRun.objects.create(task=TASK,details={'provider':'tavily','lane':lane,'ai_refined':refined})
        stats['requests']+=1
        try:
            hits=search('tavily',key,query,domain)
            boards=[];job_candidates=[];created=0;waiting=0;job_links=0
            for url,title in hits:
                checkpoint()
                # Every lane can identify recognized official ATS boards.
                if not settings_now()['paused']:
                    for provider,board_domain in QUERIES:
                        try:board=candidate(url,provider,board_domain)
                        except (ValueError,TypeError,AttributeError):continue
                        if board:boards.append(board);break
                    link=vacancy_link(url)
                    if link:
                        job_candidates.append((link,title))
                        boards.append({'name':link['name'],'provider':'structured','base_url':link['root']})
                if lane!='opportunities':continue
                lead=search_lead(url,title)
                if not lead:continue
                url,title,host=lead;p=matching(url,grants)
                if not p and (pending>=MAX_PENDING or per_host[host]>=20):continue
                _,new=OpportunitySource.objects.get_or_create(feed_url=url,defaults={'name':('Search lead: '+title)[:160],'allowed_hosts':[host],'feed_format':'hub','auto_managed':True,'approved':False,'next_due':now,'qualification_due':now,'qualification_reason':'Publisher scope matched; qualification pending' if p else PROBE_PENDING,'lead_origin':ORIGIN})
                created+=int(new)
                if new and not p:pending+=1;waiting+=1;per_host[host]+=1
            report={}
            if (boards or job_candidates) and not settings_now()['paused']:
                from campus_gigs.legacy_fence_r98 import worker_lock, fenced_atomic
                with worker_lock() as held:
                    if not held:
                        stats['recruitment_writer_deferred']=stats.get('recruitment_writer_deferred',0)+1
                    elif not settings_now()['paused']:
                        with fenced_atomic():
                            for link,title in job_candidates:
                                _,new=JobCandidate.objects.get_or_create(source_name='Search lead: '+link['name'],source_id=hashlib.sha256(link['url'].encode()).hexdigest(),defaults={'employer':link['name'],'title':title[:240] or 'Unverified recruitment link','application_url':link['url'],'review_status':'search_lead'})
                                job_links+=int(new)
                            report=register_leads(boards,False)
            stats['opportunity_leads']+=created;stats['policy_probe_leads']+=waiting;stats['job_source_leads']+=report.get('new_leads',0)
            event.details.update(opportunity_leads=created,policy_probe_leads=waiting,job_source_leads=report.get('new_leads',0),unverified_job_links=job_links);event.status='success'
        except WorkerStop:
            event.status='failed';event.details['error']='WorkerStop';raise
        except Exception as exc:
            stats['failures']+=1;event.status='failed';event.details['error']=type(exc).__name__
            if isinstance(exc,HTTPError):event.details['http_status']=exc.code
            # Never retry a paid request in this tick after an uncertain outcome.
            break
        finally:
            event.finished_at=timezone.now();event.save()
    return dict(stats,policy_probe_queue_saturated=pending>=MAX_PENDING,active_probe_total=pending)
