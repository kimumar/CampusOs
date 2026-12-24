"""Automatic bounded source scheduling; candidates require independent official-page verification."""
from datetime import timedelta
from django.db import transaction
from django.db.models import F,Q
from django.utils import timezone
from .models import Opportunity,OpportunitySource,OpportunityEvidence
from .discovery053 import fetch_feed
from .source_cache_rules056 import scope_key
from .source_fetch051 import opportunity_rows,candidate_opportunity_rows,validate_url
from .shared_source055n import retrieve
from .career_rules056 import hub_candidates,directory_leads
from .autonomous_opportunities056 import current as source_current, register, policy_for, robots_allows
from campus_gigs.duplicate_rules055l import canonical_application
from .source_fence056 import same_source
import json
from time import thread_time_ns
from .career_pipeline_m04 import prioritize_candidates, bounded_batch
from .autonomous_source_rules056 import in_scope
from accounts.worker_run056y import checkpoint, WorkerStop

def discover(limit=5):
    if type(limit) is not int or not 1<=limit<=10:raise ValueError('Invalid source limit')
    cpu_start=thread_time_ns()
    result={'processed':0,'new':0,'failures':0,'source_leads':0,'malformed_candidates':0,'scanned_distinct':0,'already_tracked':0,'deferred_candidates':0}
    from .autonomous_opportunities056 import policies
    now=timezone.now();reviewed=policies(now);digests=[p['digest'] for p in reviewed if p['domain']=='opportunities']
    eligible=OpportunitySource.objects.filter(approved=True,owner_blocked=False,next_due__lte=now).filter(Q(auto_managed=False)|Q(permission_expires__gt=now,permission_digest__in=digests))
    from .career_pipeline_m04 import CONFIGURED_FEED_ORIGIN,current_configured_feeds
    configured=~Q(lead_origin=CONFIGURED_FEED_ORIGIN)
    for url,hosts in current_configured_feeds().items():
        configured |= Q(lead_origin=CONFIGURED_FEED_ORIGIN,feed_url=url,allowed_hosts=hosts)
    eligible=eligible.filter(configured)
    result['due_sources']=eligible.count()
    for source in eligible.order_by('next_due','pk')[:limit]:
        checkpoint()
        # Claim via compare-and-swap. Crash recovery is naturally bounded by next_due.
        now=timezone.now();lease=now+timedelta(minutes=10)
        if not OpportunitySource.objects.filter(pk=source.pk,approved=True,owner_blocked=False,next_due=source.next_due).update(next_due=lease):continue
        result['processed']+=1
        try:
            source.full_clean();hosts=set(source.allowed_hosts)
            if not source_current(source):
                OpportunitySource.objects.filter(pk=source.pk,next_due=lease,owner_blocked=False).update(next_due=now+timedelta(hours=1))
                continue
            if source.auto_managed and not robots_allows(source.feed_url):
                OpportunitySource.objects.filter(pk=source.pk,next_due=lease).update(approved=False,qualification_due=now,qualification_reason="Access policy denied");continue
            scope=scope_key('opportunities',str(source.pk),[source.feed_url,sorted(hosts),source.feed_format,source.permission_digest])
            leads=[];directories=[]
            if source.feed_format=='hub':
                raw=retrieve(source.feed_url,hosts,'page',scope=scope)
                rows,leads=hub_candidates(raw,source.feed_url,hosts,limit=1000)
                from .structured_opportunities_m04 import structured_rows
                rows=structured_rows(raw,source.feed_url,hosts)+rows
                from .research_adapters_m08 import euraxess_rows
                rows=euraxess_rows(raw,source.feed_url,hosts)+rows
                if source.auto_managed:
                    p=policy_for(source.feed_url)
                    from .opportunity_policy_r82 import assert_current_document
                    assert_current_document(raw,p)
                    if p and p.get('exact_url_r82'):
                        from .career_search_m04 import register_probe_leads
                        result['source_leads']+=register_probe_leads([(r['source_url'],r['title'],'hub') for r in rows if not in_scope(r['source_url'],p)],source.feed_url,now)
                    from .opportunity_bootstrap056aa import direct_seed_candidate
                    rows+=direct_seed_candidate(raw,source.feed_url)
                    from .career_discovery_rules_m04 import ORIGIN,direct_candidate,pagination
                    if source.lead_origin in (ORIGIN,'https://api.tech.ec.europa.eu/search-api/prod/rest/search') or (p and p.get('exact_url_r82')):rows+=direct_candidate(raw,source.feed_url)
                    directories=directory_leads(raw,source.feed_url,lambda url:any(g['domain']=='opportunities' and in_scope(url,g) for g in reviewed))
                    p=policy_for(source.feed_url)
                    if p:directories += [(u,"hub") for u in pagination(raw,source.feed_url,lambda url:in_scope(url,p))]
            elif source.feed_format=='json':
                data=json.loads(retrieve(source.feed_url,hosts,'json',scope=scope))
                rows,rejected=candidate_opportunity_rows(data,hosts);result['malformed_candidates']+=rejected
            else:rows=fetch_feed(source.feed_url,hosts,scope=scope,allow_title_only=source.auto_managed)
            with transaction.atomic():
                current=OpportunitySource.objects.select_for_update().filter(pk=source.pk,approved=True,next_due=lease,feed_url=source.feed_url).first()
                if not current or not same_source(source,current) or not source_current(current):continue
                count=0;lead_count=0
                for url in leads:
                    if current.auto_managed:
                        lead_count+=int(register(url,"feed",current.feed_url,now,reviewed_policies=reviewed));continue
                    from urllib.parse import urlsplit
                    _,created=OpportunitySource.objects.get_or_create(feed_url=url,defaults={'name':('Review feed: '+url)[:160],'allowed_hosts':[urlsplit(url).hostname],'feed_format':'feed','approved':False,'auto_managed':True,'next_due':now,'qualification_due':now,'qualification_reason':'Automatic policy discovery scheduled','lead_origin':current.feed_url})
                    lead_count+=int(created)
                for url,fmt in directories:
                    lead_count+=int(register(url,fmt,current.feed_url,now,reviewed_policies=reviewed))
                # Query bounded chunks; do not repeatedly admit the first 100 known links.
                p=policy_for(current.feed_url) if current.auto_managed else None
                def permitted(url):
                    try:validate_url(url,set(current.allowed_hosts))
                    except (ValueError,TypeError):return False
                    return not current.auto_managed or bool(p and p['digest']==current.permission_digest and in_scope(url,p))
                urls=list(dict.fromkeys(canonical_application(r['source_url']) or r['source_url'] for r in rows[:1000] if permitted(r['source_url'])))
                known={}
                for offset in range(0,len(urls),200):
                    existing=Opportunity.objects.filter(source_url__in=urls[offset:offset+200]).select_related('assessment__source')
                    for item in existing:
                        ev=getattr(item,'assessment',None)
                        from .opportunity_bootstrap056aa import editorial_data
                        known[item.source_url]=2 if item.owner_blocked_r137 or editorial_data(item,now) or (ev and (ev.status=='owner_blocked' or ev.source_id==current.pk or source_current(ev.source,item.source_url))) else 1
                selected,counts=prioritize_candidates(rows,known,permitted)
                for key,value in counts.items():result[key]+=value
                for row in selected:
                    if not permitted(row["source_url"]):continue
                    # Remove only known tracking keys; keep identity-bearing query parameters.
                    canonical=canonical_application(row['source_url']) or row['source_url']
                    if not permitted(canonical):continue
                    item,created=Opportunity.objects.get_or_create(source_url=canonical,defaults={k:v for k,v in row.items() if k!='source_url'})
                    from .opportunity_bootstrap056aa import editorial_data
                    if not created and (item.owner_blocked_r137 or editorial_data(item,now)):continue
                    ev,ev_created=OpportunityEvidence.objects.get_or_create(opportunity=item,defaults={'source':current,'checked_at':now,'next_due':now,'status':'review'})
                    if not ev_created and ev.source_id!=current.pk and ev.status!='owner_blocked' and not source_current(ev.source,item.source_url):
                        # Preserve saved/application identity; new source must independently reverify.
                        OpportunityEvidence.objects.filter(pk=ev.pk,source_id=ev.source_id).update(source=current,status='review',reason='Alternate approved source; revalidation pending',next_due=now,content_sha256='',verified_permission_digest='',eligibility_excerpt='',deadline_excerpt='',funding_status='unknown',funding_excerpt='')
                    count+=int(created)
                # When useful links remain, continue on the normal scheduler, not a tight loop.
                current.next_due=timezone.now()+(timedelta(minutes=30) if counts['deferred_candidates'] else timedelta(hours=current.refresh_hours))
                current.last_success=timezone.now();current.failures=0;current.last_error='';current.discovered+=count
                current.save(update_fields=['next_due','last_success','failures','last_error','discovered']);result['new']+=count;result['source_leads']+=lead_count
        except WorkerStop:
            OpportunitySource.objects.filter(pk=source.pk,next_due=lease).update(next_due=timezone.now())
            raise
        except Exception as exc:
            failures=min(source.failures+1,30)
            OpportunitySource.objects.filter(pk=source.pk,next_due=lease).update(next_due=timezone.now()+timedelta(hours=min(168,2**min(failures,7))),failures=failures,last_error=type(exc).__name__[:100]);result['failures']+=1
    result['thread_cpu_ms']=max(0,(thread_time_ns()-cpu_start)//1000000)
    return result


def discover_adaptive():
    """Use the same scheduled task, raising the bounded batch only when due."""
    from .career_visibility056 import visible
    from campus_gigs.career_scale_r80 import bounded_passes
    due=len(list(OpportunitySource.objects.filter(approved=True,owner_blocked=False,next_due__lte=timezone.now()).values_list('pk',flat=True)[:10]))
    return bounded_passes(lambda:discover(limit=bounded_batch(due)),critical=visible().count()<1000,max_passes=3,seconds=100,progress_key='processed',checkpoint=checkpoint)
