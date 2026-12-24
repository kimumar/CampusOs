"""Bounded, recurring opportunity source qualification and recovery.
Publisher grants are trust anchors; descendant feeds are approved automatically.
Existing manually managed sources are never silently converted or re-enabled.
"""
import os
from datetime import timedelta
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from django.db import transaction
from django.utils import timezone
from .models import OpportunitySource
from .autonomous_source_rules056 import grants,in_scope,score
from .source_fetch051 import PinnedConnection,resolve_public
from .shared_source055n import retrieve
from .source_cache_rules056 import scope_key
from .discovery053 import parse_feed
from .career_rules056 import hub_candidates,directory_leads
from .source_fetch051 import candidate_opportunity_rows
import json
from accounts.worker_run056y import checkpoint, WorkerStop


def policies(now=None):
    now=now or timezone.now()
    explicit=grants(os.environ.get('CW_CAREER_PUBLISHER_GRANTS',''),now)
    from .models import OpportunityPublisherGrant056Y
    from .publisher_directory_rules056 import merge_policies
    reviewed=[]; revoked=[]
    for row in OpportunityPublisherGrant056Y.objects.order_by('pk').iterator(chunk_size=100):
        try:
            for grant in grants(json.dumps([row.declaration]),now):
                if grant['domain']=='opportunities' and grant['digest']==row.digest:
                    (reviewed if row.active else revoked).append(grant)
        except (ValueError,TypeError,KeyError,AttributeError):continue
    explicit=merge_policies(explicit,reviewed)
    from .opportunity_policy_r82 import available
    discovered=available(now)
    from .publisher_directory056 import available_grants
    try:discovered+=available_grants(now)
    except (ValueError,TypeError,KeyError):pass
    # Scoped explicit and manifest grants take priority. Exact-page licences only fill uncovered URLs.
    from .publisher_directory_rules056 import overlap
    discovered=[p for p in discovered if not any((in_scope(p['exact_url_r82'],q) if p.get('exact_url_r82') else overlap(p,q)) for q in revoked)]
    exact=[p for p in discovered if p.get('exact_url_r82')]
    merged=merge_policies(explicit,[p for p in discovered if not p.get('exact_url_r82')])
    return merged+[p for p in exact if not any(in_scope(p['exact_url_r82'],q) for q in merged if q['domain']=='opportunities')]

def policy_for(url,domain='opportunities',now=None):
    try:return next((p for p in policies(now) if p['domain']==domain and in_scope(url,p)),None)
    except (ValueError,TypeError,KeyError,AttributeError):return None

def current(source,url=None,now=None):
    if source.owner_blocked or not source.approved:return False
    if not source.auto_managed:
        from .source_fetch051 import validate_url
        from .career_pipeline_m04 import CONFIGURED_FEED_ORIGIN,current_configured_feeds
        if source.lead_origin==CONFIGURED_FEED_ORIGIN and current_configured_feeds().get(source.feed_url)!=source.allowed_hosts:return False
        try:validate_url(url or source.feed_url,set(source.allowed_hosts))
        except (ValueError,TypeError):return False
        return True
    now=now or timezone.now()
    if not source.permission_expires or source.permission_expires<=now:return False
    p=policy_for(source.feed_url,now=now)
    return bool(p and p['digest']==source.permission_digest and source.allowed_hosts==[p['host']] and in_scope(url or source.feed_url,p))

def robots_allows(url):
    from .source_admission_r97 import source_admission
    with source_admission(urlsplit(url).hostname) as check:
        return _robots_allows(url,check)

def _robots_allows(url,check):
    # No redirect, private DNS, unbounded response, or guessed permission.
    host=urlsplit(url).hostname;conn=PinnedConnection(host,resolve_public(host)[0])
    try:
        from .optional_transport_r123 import reserve_exchange
        headers={'User-Agent':'CampusWalkPublicSource/1','Accept-Encoding':'identity'}
        reserve_exchange(check,'/robots.txt',headers)
        conn.request('GET','/robots.txt',headers=headers);r=conn.getresponse()
        check()
        if r.status==404:return True
        if r.status!=200 or r.getheader('Content-Encoding','identity').lower()!='identity':return False
        from .bounded_read_r97 import bounded_read
        raw=bounded_read(r,200000,check)
        if len(raw)>200000:return False
        parser=RobotFileParser();parser.parse(raw.decode('utf-8-sig').splitlines());return parser.can_fetch('CampusWalkPublicSource',url)
    finally:conn.close()

def rows_for(source,p):
    hosts={p['host']};scope=scope_key('opportunities',str(source.pk),[p['digest'],source.feed_url,source.feed_format])
    kind={'hub':'page','feed':'feed','json':'json'}[source.feed_format]
    raw=retrieve(source.feed_url,hosts,kind,fresh=True,scope=scope)
    if kind=='page':
        from .opportunity_policy_r82 import assert_current_document
        assert_current_document(raw,p)
        rows,leads=hub_candidates(raw,source.feed_url,hosts,limit=1000)
        from .structured_opportunities_m04 import structured_rows
        rows=structured_rows(raw,source.feed_url,hosts)+rows
        from .research_adapters_m08 import euraxess_rows
        rows=euraxess_rows(raw,source.feed_url,hosts)+rows
        # EU public detail calls require a separately reviewed API permission switch.
        from .eu_funding_discovery_m04 import detail_rows
        rows+=detail_rows(source.feed_url,p)
        from .opportunity_bootstrap056aa import direct_seed_candidate
        rows+=direct_seed_candidate(raw,source.feed_url)
        from .career_discovery_rules_m04 import ORIGIN,direct_candidate,pagination
        if source.lead_origin in (ORIGIN,'https://api.tech.ec.europa.eu/search-api/prod/rest/search') or p.get('exact_url_r82'):rows+=direct_candidate(raw,source.feed_url)
        leads+=pagination(raw,source.feed_url,lambda url:in_scope(url,p))
        leads += [u for u,_ in directory_leads(raw,source.feed_url,lambda url:in_scope(url,p))]
    elif kind=='feed':rows,leads=parse_feed(raw,hosts,allow_title_only=True),[]
    else:rows,leads=candidate_opportunity_rows(json.loads(raw),hosts)[0],[]
    if p.get('exact_url_r82'):
        # A licensed hub may discover other pages, but cannot authorize them.
        from .career_search_m04 import register_probe_leads
        register_probe_leads([(r['source_url'],r['title'],'hub') for r in rows if not in_scope(r['source_url'],p)],source.feed_url,timezone.now())
    return [r for r in rows if in_scope(r['source_url'],p)], [u for u in leads if in_scope(u,p)]

def register(url,fmt,origin,now,reviewed_policies=None):
    # Snapshot only seeds unapproved leads; qualification rechecks live permission.
    p=policy_for(url,now=now) if reviewed_policies is None else next((g for g in reviewed_policies if g['domain']=='opportunities' and in_scope(url,g)),None)
    if not p:return False
    _,created=OpportunitySource.objects.get_or_create(feed_url=url,defaults={'name':p['publisher'][:160],'allowed_hosts':[p['host']],'feed_format':fmt,'approved':False,'auto_managed':True,'next_due':now,'qualification_due':now,'lead_origin':origin})
    return created

def qualify(limit=5):
    if type(limit) is not int or not 1<=limit<=10:raise ValueError('Invalid source limit')
    now=timezone.now();stats=dict(seeded=0,checked=0,approved=0,suspended=0,waiting=0,failed=0)
    all_policies=[p for p in policies(now) if p['domain']=='opportunities']
    # Reconsider all waiting sources as soon as a grant is available.
    from .career_search_m04 import promote
    stats['promoted_r80']=promote(all_policies,now)
    # Seed once per publisher policy, not per job or opportunity. Existing owner blocks preserved.
    for p in all_policies:
        for seed in p['seeds']:
            stats['seeded']+=int(register(seed['url'],seed['format'],'',now,reviewed_policies=[p]))
    # Immediate visibility also checks expiry and policy digest; revoke records with invalid grant.
    allowed_digests=[p['digest'] for p in all_policies]
    auto=OpportunitySource.objects.filter(auto_managed=True)
    stats['suspended']+=auto.filter(approved=True).exclude(permission_digest__in=allowed_digests).update(approved=False,qualification_reason='Permission policy removed or revised',qualification_due=now)
    stats['suspended']+=auto.filter(approved=True,permission_expires__lte=now).update(approved=False,qualification_reason='Permission expired',qualification_due=now)
    stats['suspended']+=auto.filter(approved=True,owner_blocked=True).update(approved=False,qualification_reason='Owner blocked')
    # Two lanes: qualified-scope work and independent policy discovery. Never park a source indefinitely.
    from .opportunity_policy_rules_r82 import EXCLUDED
    from .opportunity_policy_r82 import resolve
    due=auto.filter(owner_blocked=False,qualification_due__lte=now).order_by('qualification_due','pk')
    actionable=[];probes=[];probe_hosts=set();probe_limit=max(1,min(5,limit))
    scanned=0;deferred=[]
    scan_limit=max(100,20*limit)
    for s in due[:scan_limit].iterator(chunk_size=100):
        scanned+=1
        checkpoint()
        p=next((p for p in all_policies if in_scope(s.feed_url,p)),None)
        if p:
            if len(actionable)<limit:actionable.append((s,p))
        elif len(probes)<probe_limit and urlsplit(s.feed_url).hostname not in probe_hosts:
            probes.append(s);probe_hosts.add(urlsplit(s.feed_url).hostname)
        elif not p and urlsplit(s.feed_url).hostname in probe_hosts:
            deferred.append((s.pk,s.qualification_due))
        if len(actionable)>=limit and len(probes)>=probe_limit:break
    # Only rows sharing a selected probe host may be delayed briefly. No grant or
    # eligibility is fabricated, and current source changes win the CAS.
    for pk,expected in deferred:
        checkpoint();auto.filter(pk=pk,owner_blocked=False,qualification_due=expected).update(qualification_due=now+timedelta(minutes=30))
    stats['scan_rows_r101']=scanned;stats['same_host_deferred_r101']=len(deferred)
    stats['scan_capped_r101']=int(scanned==scan_limit)
    stats['policy_probes']=0;stats['excluded']=0;stats['retry_scheduled']=0
    for s in probes:
        checkpoint();lease=now+timedelta(minutes=20)
        if auto.filter(pk=s.pk,owner_blocked=False,qualification_due=s.qualification_due).update(qualification_due=lease)!=1:continue
        stats['policy_probes']+=1
        try:
            p=resolve(s,timezone.now())
            if p:
                if auto.filter(pk=s.pk,owner_blocked=False,qualification_due=lease,feed_url=s.feed_url,feed_format=s.feed_format,allowed_hosts=s.allowed_hosts).update(qualification_due=timezone.now(),qualification_reason='Published policy verified; qualification scheduled'):
                    stats['retry_scheduled']+=1
                    # Use vacant qualification capacity in this run. Re-read the row
                    # after CAS; the normal lane rechecks the live policy.
                    if len(actionable)<limit:
                        refreshed=auto.filter(pk=s.pk,owner_blocked=False).first()
                        if refreshed:actionable.append((refreshed,p))
            else:
                stats['excluded']+=auto.filter(pk=s.pk,qualification_due=lease,owner_blocked=False,feed_url=s.feed_url,feed_format=s.feed_format,allowed_hosts=s.allowed_hosts).update(approved=False,permission_digest='',permission_expires=None,qualification_due=timezone.now()+timedelta(days=7),qualification_reason=EXCLUDED+'no applicable published policy')
        except WorkerStop:
            auto.filter(pk=s.pk,qualification_due=lease).update(qualification_due=timezone.now());raise
        except Exception as exc:
            auto.filter(pk=s.pk,qualification_due=lease,owner_blocked=False,feed_url=s.feed_url,feed_format=s.feed_format,allowed_hosts=s.allowed_hosts).update(approved=False,qualification_due=timezone.now()+timedelta(hours=12),qualification_reason=EXCLUDED+type(exc).__name__[:80]);stats['failed']+=1
    stats['checked']+=stats['policy_probes']
    for s,p in actionable:
        checkpoint()
        lease=now+timedelta(minutes=20)
        if auto.filter(pk=s.pk,owner_blocked=False,qualification_due=s.qualification_due).update(qualification_due=lease)!=1:continue
        stats['checked']+=1
        try:
            if not p or s.allowed_hosts!=[p['host']] or s.feed_format not in ('hub','feed','json'):
                result=(False,0,'No current matching publisher grant',now+timedelta(days=1))
            elif not robots_allows(s.feed_url):result=(False,0,EXCLUDED+'robots or access policy denies retrieval',now+timedelta(days=1))
            else:
                rows,leads=rows_for(s,p)
                # Valid parse plus relevant candidate URLs, or a recognized hub/feed lead.
                # Freshness is not presumed: listing deadlines are checked separately.
                points,approved=score(permission=True,authentic=True,robots=True,quality=bool(rows or leads),relevance=bool(rows or leads),reliable=True,fresh=False)
                result=(approved,points,'Qualified publisher scope and usable feed' if approved else EXCLUDED+'no usable candidates',now+timedelta(days=7 if approved else 1))
            ok,points,reason,due=result
            if ok:due=min(due,max(now+timedelta(minutes=15),p['expiry']-timedelta(hours=1)))
            with transaction.atomic():
                q=auto.select_for_update().filter(pk=s.pk,owner_blocked=False,qualification_due=lease,feed_url=s.feed_url,feed_format=s.feed_format,allowed_hosts=s.allowed_hosts).first()
                if not q:continue
                live=policy_for(q.feed_url)
                if ok and (not live or live['digest']!=p['digest']):
                    q.approved=False;q.qualification_reason='Permission changed during qualification';q.qualification_due=timezone.now();q.save(update_fields=['approved','qualification_reason','qualification_due']);stats['waiting']+=1;continue
                previous_digest=q.permission_digest
                q.approved=ok;q.qualification_score=points;q.qualification_reason=reason;q.qualification_due=due;q.permission_digest=p['digest'] if ok else '';q.permission_expires=min(p['expiry'],due+timedelta(hours=1)) if ok else None
                if ok and not s.approved:q.next_due=now
                q.save(update_fields=['approved','qualification_score','qualification_reason','qualification_due','permission_digest','permission_expires','next_due'])
                if ok and previous_digest!=q.permission_digest:
                    from .models import OpportunityEvidence
                    OpportunityEvidence.objects.filter(source=q).update(next_due=timezone.now())
            stats['approved' if ok else 'excluded']+=1
        except WorkerStop:
            auto.filter(pk=s.pk,qualification_due=lease).update(qualification_due=timezone.now())
            raise
        except Exception as exc:
            auto.filter(pk=s.pk,qualification_due=lease,owner_blocked=False,feed_url=s.feed_url,feed_format=s.feed_format,allowed_hosts=s.allowed_hosts).update(approved=False,qualification_reason=EXCLUDED+type(exc).__name__[:80],qualification_due=now+timedelta(hours=12))
            stats['failed']+=1
    return stats
