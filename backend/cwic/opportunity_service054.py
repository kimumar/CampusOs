from time import thread_time_ns
import os
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from .models import Opportunity,OpportunityEvidence
from .opportunity_rules054 import fetch_page,assess
from .source_cache_rules056 import scope_key
from .autonomous_opportunities056 import current as source_current, robots_allows
from .source_fence056 import same_source
from accounts.worker_run056y import checkpoint, WorkerStop
from .career_ai_r139 import bounded_review_batch

@bounded_review_batch
def verify_candidates(limit=5):
    if type(limit) is not int or not 1<=limit<=10:raise ValueError('Invalid batch')
    cpu_start=thread_time_ns()
    now=timezone.now();summary={'checked':0,'confirmed':0,'published':0,'review':0,'failed':0,'expired':0}
    # Automatic publication is user-approved for qualified sources; explicit 0 pauses new publication.
    auto=os.environ.get('CW_OPPORTUNITY_AUTO_PUBLISH','1')=='1'
    # Disable only automatically published listings from revoked sources or stale evidence.
    Opportunity.objects.filter(assessment__auto_published=True,published=True,assessment__source__approved=False).update(published=False)
    Opportunity.objects.filter(assessment__auto_published=True,published=True,assessment__checked_at__lt=now-timedelta(days=7)).update(published=False)
    from django.db.models import Q
    from .career_pipeline_m04 import verification_quota
    from .autonomous_opportunities056 import policies
    digests=[p['digest'] for p in policies(now) if p['domain']=='opportunities']
    eligible=OpportunityEvidence.objects.filter(source__approved=True,source__owner_blocked=False,opportunity__owner_blocked_r137=False,next_due__lte=now).exclude(status='owner_blocked').filter(Q(source__auto_managed=False)|Q(source__permission_expires__gt=now,source__permission_digest__in=digests)).select_related('source','opportunity').order_by('next_due','pk')
    from .career_pipeline_m04 import CONFIGURED_FEED_ORIGIN,current_configured_feeds
    configured=~Q(source__lead_origin=CONFIGURED_FEED_ORIGIN)
    for url,hosts in current_configured_feeds().items():
        configured |= Q(source__lead_origin=CONFIGURED_FEED_ORIGIN,source__feed_url=url,source__allowed_hosts=hosts)
    eligible=eligible.filter(configured)
    fresh,regular=verification_quota(limit)
    if limit==1:
        # Oldest due across all lanes; tiny manual runs cannot starve retries.
        queue=list(eligible[:1])
    else:
        first=list(eligible.filter(content_sha256='',failures=0)[:fresh]);seen={x.pk for x in first}
        remaining=eligible.exclude(pk__in=seen)
        # Reserve an active recheck only when another regular slot remains.
        active=list(remaining.filter(status='confirmed',opportunity__published=True)[:regular//2]);seen.update(x.pk for x in active)
        review=list(remaining.exclude(pk__in=seen)[:max(0,regular-len(active))]);seen.update(x.pk for x in review)
        queue=(first+active+review)[:limit];seen={x.pk for x in queue}
        queue+=list(eligible.exclude(pk__in=seen)[:limit-len(queue)])
    for a in queue:
        checkpoint()
        lease=now+timedelta(minutes=10)
        if OpportunityEvidence.objects.filter(pk=a.pk,next_due=a.next_due,opportunity__owner_blocked_r137=False,source__owner_blocked=False,source__approved=True).exclude(status='owner_blocked').update(next_due=lease)!=1:continue
        summary['checked']+=1
        try:
            a.source.full_clean()
            if not source_current(a.source,a.opportunity.source_url):
                with transaction.atomic():
                    if OpportunityEvidence.objects.filter(pk=a.pk,next_due=lease).update(next_due=now+timedelta(days=1),status='review',reason='Source authorization no longer current',verified_permission_digest=''):
                        Opportunity.objects.filter(pk=a.opportunity_id,published=True).update(published=False)
                continue
            if a.source.auto_managed and not robots_allows(a.opportunity.source_url):
                with transaction.atomic():
                    locked=OpportunityEvidence.objects.select_for_update().filter(pk=a.pk,next_due=lease).first()
                    if locked:
                        locked.status='excluded';locked.reason='Access policy denied';locked.next_due=now+timedelta(days=1);locked.verified_permission_digest=''
                        locked.save(update_fields=['status','reason','next_due','verified_permission_digest'])
                        Opportunity.objects.filter(pk=locked.opportunity_id,published=True).update(published=False)
                        summary['review']+=1
                continue
            raw=fetch_page(a.opportunity.source_url,set(a.source.allowed_hosts),scope=scope_key('opportunities',str(a.source_id),[a.source.feed_url,sorted(a.source.allowed_hosts),a.source.feed_format,a.source.permission_digest]))
            from .autonomous_opportunities056 import policy_for
            from .opportunity_policy_r82 import assert_current_document
            policy=policy_for(a.source.feed_url) if a.source.auto_managed else None
            assert_current_document(raw,policy)
            result=assess(raw,a.opportunity.title,now,official_url=a.opportunity.source_url,hosts=set(a.source.allowed_hosts))
            recovered_by_ai=False
            from .career_ai_r139 import enabled as career_ai_enabled,recover as career_ai_recover
            from .career_ai_rules_r139 import OPPORTUNITY_REASONS,digest
            if career_ai_enabled() and result['status']=='review' and result['reason'] in OPPORTUNITY_REASONS:
                from .opportunity_rules054 import career_visible_text
                def current_ai_source():
                    live=OpportunityEvidence.objects.select_related('source','opportunity').filter(pk=a.pk,next_due=lease,source__approved=True,source__owner_blocked=False,opportunity__owner_blocked_r137=False).exclude(status='owner_blocked').first()
                    return bool(live and same_source(a.source,live.source) and live.opportunity.source_url==a.opportunity.source_url and live.opportunity.title==a.opportunity.title and source_current(live.source,live.opportunity.source_url))
                try:
                    text=career_visible_text(raw,a.opportunity.title)
                    source_id=digest([a.source_id,a.source.feed_url,a.source.feed_format,a.source.allowed_hosts,a.source.permission_digest,str(a.source.permission_expires),a.source.auto_managed])
                    quote=career_ai_recover('opportunities',source_id,[a.opportunity_id,a.opportunity.source_url,a.opportunity.title,result['content_sha256']],text,result['reason'],current_ai_source)
                    if quote is not None:
                        recovered=assess(raw,a.opportunity.title,now,official_url=a.opportunity.source_url,hosts=set(a.source.allowed_hosts),recovery_quote=quote)
                        if recovered['status']=='confirmed':
                            result=recovered;recovered_by_ai=True
                except (ValueError,TypeError):pass
            if policy and policy.get('exact_url_r82'):
                # Keep factual status/deadline and attribution, not copied eligibility/funding prose.
                for field in ('eligibility_excerpt','deadline_excerpt','funding_excerpt'):result[field]=''
            with transaction.atomic():
                current=OpportunityEvidence.objects.select_for_update().select_related('source').filter(pk=a.pk,next_due=lease,source__approved=True).exclude(status='owner_blocked').first()
                if not current or not same_source(a.source,current.source) or not source_current(current.source,a.opportunity.source_url):continue
                item=Opportunity.objects.select_for_update().get(pk=current.opportunity_id)
                if item.owner_blocked_r137 or item.source_url!=a.opportunity.source_url or item.title!=a.opportunity.title:continue
                previous_digest=current.content_sha256
                for k in ('status','reason','content_sha256','eligibility_excerpt','deadline_excerpt','funding_status','funding_excerpt'):setattr(current,k,result[k])
                current.verified_permission_digest=current.source.permission_digest if current.source.auto_managed and result['status']=='confirmed' else ''
                current.checked_at=now;current.next_due=now+timedelta(hours=24 if result['status']=='confirmed' else 168);current.failures=0
                # An unsuccessful independent assessment is an explicit nonpublication outcome, not a manual hold.
                # Uncertain evidence stays review-only, never an assertion of exclusion.
                if result['status']=='confirmed' and result['deadline'] is not None and result['deadline']<=timezone.now():
                    result['status']='expired';current.status='expired';current.reason='Explicit deadline expired during verification';current.verified_permission_digest=''
                if result['status']=='confirmed':
                    summary['confirmed']+=1
                    if item.published or auto:
                        was_published=item.published
                        if not was_published or previous_digest!=result['content_sha256'] or item.deadline!=result['deadline'] or item.verified_at is None:item.verified_at=now
                        item.deadline=result['deadline'];item.published=True;current.auto_published=True
                        item.save(update_fields=['deadline','verified_at','published']);summary['published']+=int(not was_published)
                else:
                    summary['expired' if result['status']=='expired' else 'review']+=1
                    if item.published:item.published=False;item.save(update_fields=['published'])
                current.save()
                if recovered_by_ai:summary['career_ai_evidence_recovered_r139']=summary.get('career_ai_evidence_recovered_r139',0)+1
        except WorkerStop:
            OpportunityEvidence.objects.filter(pk=a.pk,next_due=lease).update(next_due=timezone.now())
            raise
        except Exception:
            f=min(a.failures+1,20);OpportunityEvidence.objects.filter(pk=a.pk,next_due=lease).update(failures=f,next_due=now+timedelta(hours=min(72,2**min(f,6))));summary['failed']+=1
    summary['thread_cpu_ms']=max(0,(thread_time_ns()-cpu_start)//1000000)
    summary['cpu_ms_per_new_qualified']=summary['thread_cpu_ms']/summary['published'] if summary['published'] else None
    return summary


def verify_adaptive():
    from .career_visibility056 import visible
    from campus_gigs.career_scale_r80 import bounded_passes
    return bounded_passes(lambda:verify_candidates(limit=10),critical=visible().count()<1000,max_passes=3,seconds=100,progress_key='checked',checkpoint=checkpoint)
