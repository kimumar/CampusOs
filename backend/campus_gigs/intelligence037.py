"""Persistent discovery/validation and recovery. No inferred reuse consent."""
from collections import Counter
from datetime import timedelta
from urllib.parse import urlsplit
from django.db import transaction
from django.db.models import Q, Count
from django.utils import timezone
from .models import JobSource, JobOpportunity, MaintenanceRun, SourceEvidence037, JobCandidate
from .source_registry035 import register_leads, import_bundled
from .engine036 import config, audit, run, FEEDS
from .adapters036 import collect, hosts_for, normalize_feed, collect_authorized_feed
from .safety036 import Transport, checked
from .strategy037 import plan, extract_boards
from .automation_control035 import settings_now, SOURCE
from .discover036 import discover_rotating, CATEGORIES
from .autonomy042 import auto_approve_public_sources, status as autonomy_status
import json
from pathlib import Path

TASK='gigs037_intelligence'

def valid_https(url):
    try:
        host=urlsplit(url).hostname
        return bool(host and checked(url,{host}))
    except (ValueError,TypeError):return False

def probe(source, ev):
    now=timezone.now()
    # Never request a board or employer site without recorded discovery permission.
    if not (source.terms_checked_at and source.distribution_permitted):
        ev.status='review_required';ev.last_error='Documented indexing permission required';ev.last_probe=now;ev.save();return
    if not source.enabled:
        # Owner disabled sources stay disabled, unless owner has explicitly queued this exact source.
        if ev.status not in ('approved_pending_probe','degraded'):return
    if ev.permission_expires and ev.permission_expires<=now:
        source.enabled=False;source.save(update_fields=['enabled']);ev.status='review_required';ev.last_error='Permission expired';ev.last_probe=now;ev.save();return
    ev.status='validating';ev.last_probe=now;ev.save()
    try:
        cfg=config(source)
        if ev.official_employer_url:
            if not valid_https(ev.official_employer_url):raise ValueError('Invalid official employer URL')
            host=urlsplit(ev.official_employer_url).hostname
            page=Transport({host},budget=5).public_page(ev.official_employer_url).decode('utf-8','replace')
            found=extract_boards(page)
            if cfg['provider'] in ('greenhouse','lever','ashby','workable','smartrecruiters'):
                from .source_registry035 import PREFIXES
                # Board on the supplied employer career page must match exact provider and token.
                if not any(r['provider']==cfg['provider'] and urlsplit(r['base_url']).path.strip('/').casefold()==cfg['board'].casefold() for r in found):raise ValueError('Employer page does not link this board')
            register_leads(found,False)
        t=Transport(hosts_for(cfg),budget=12)
        if cfg['provider'] in FEEDS:result=collect_authorized_feed(cfg,t)
        else:result=collect(cfg,t)
        if result['errors'] and not result.get('partial'):raise ValueError('Incomplete provider response')
        ev.raw_count=len(result['candidates']);ev.status='connected';ev.last_error='';ev.details={**(ev.details or {}),'requests':t.requests,'identity_basis':'owner recorded employer and permission' if ev.official_employer_url else 'existing owner approval (legacy)'}
        if not source.enabled:
            # Only a recorded, unexpired, explicitly approved source can be auto-enabled.
            if not (ev.official_employer_url and ev.permission_url and ev.permission_note and ev.permission_expires and ev.permission_expires>now):raise ValueError('Approval evidence incomplete')
            with transaction.atomic():
                current=JobSource.objects.select_for_update().get(pk=source.pk)
                current_ev=SourceEvidence037.objects.select_for_update().get(pk=ev.pk)
                if not current.distribution_permitted or not current.terms_checked_at or current_ev.status!='validating' or current_ev.permission_expires!=ev.permission_expires:raise ValueError('Approval changed during validation')
                current.enabled=True;current.save(update_fields=['enabled'])
    except Exception as exc:
        ev.status='degraded';ev.last_error=type(exc).__name__;ev.details={'error_type':type(exc).__name__}
    ev.save()

def register_and_validate(batch):
    root=Path(__file__).resolve().parent/'discovery'
    stats=Counter(import_bundled())
    for filename in ('leads036.json','leads037.json','leads039.json','leads043.json'):
        p=root/filename
        if p.exists():stats.update(register_leads(json.loads(p.read_text())['sources'],False))
    from .growth039 import import_link_leads
    stats.update(import_link_leads(root/'job_links039.json'))
    # Create persistent lifecycle rows; no fake board records for research-only names.
    known=set(SourceEvidence037.objects.values_list('source_id',flat=True))
    SourceEvidence037.objects.bulk_create([SourceEvidence037(source_id=x) for x in JobSource.objects.exclude(pk__in=known).values_list('pk',flat=True)],ignore_conflicts=True,batch_size=200)
    now=timezone.now()
    SourceEvidence037.objects.filter(source__enabled=False,status__in=['connected','operational']).update(status='disabled')
    expired=SourceEvidence037.objects.filter(permission_expires__lte=now,source__enabled=True)
    for ev in expired.select_related('source'):
        ev.source.enabled=False;ev.source.save(update_fields=['enabled']);ev.status='review_required';ev.last_error='Permission expired';ev.save()
    # Do not probe unapproved sources; mark them for owner review in one query.
    SourceEvidence037.objects.filter(Q(source__terms_checked_at__isnull=True)|Q(source__distribution_permitted=False),status='discovered').update(status='review_required',last_error='Documented indexing permission required')
    due=SourceEvidence037.objects.filter(Q(source__enabled=True)|Q(status='approved_pending_probe')|Q(status='degraded',permission_expires__gt=now),source__distribution_permitted=True,source__terms_checked_at__isnull=False).filter(Q(last_probe__isnull=True)|Q(last_probe__lt=now-timedelta(days=1))).select_related('source').order_by('last_probe','pk')
    from . import licensed040 as licensed
    from .autonomy_policy042 import PUBLIC_API_POLICIES
    for ev in due.exclude(source__access_method=licensed.PROVIDER).exclude(source__access_method__in=list(PUBLIC_API_POLICIES))[:batch]:probe(ev.source,ev);stats['probed']+=1;stats[ev.status]+=1
    for k,v in licensed.discover_directory().items():stats[k]=v
    for k,v in licensed.approve_batch(min(12,batch)).items():stats['licensed_'+k]+=v
    return dict(stats)

def summary(*, dashboard=False, now=None):
    from .metrics055 import DASHBOARD_LIMIT,HISTORY_LIMIT,HOLD_LIMIT,backlog_visibility,optional_meter,measured,mapping
    now=now or timezone.now()
    a=audit(dashboard_limit=DASHBOARD_LIMIT,now=now) if dashboard else audit();a['unverified_search_links']=JobCandidate.objects.filter(review_status='search_lead').count();a['source_lifecycle']=dict(SourceEvidence037.objects.order_by().values('status').annotate(n=Count('pk')).values_list('status','n'))
    events=MaintenanceRun.objects.filter(task=SOURCE,started_at__gte=now-timedelta(days=7),started_at__lte=now).order_by('-pk').values_list('details',flat=True)
    if dashboard:
        events=list(events[:HISTORY_LIMIT+1]);a['history_window']={'examined':min(len(events),HISTORY_LIMIT),'truncated':len(events)>HISTORY_LIMIT};events=events[:HISTORY_LIMIT]
    counters=Counter()
    for e in events:
        for k,v in e.items():
            if k not in ('source_id','failures') and (type(v) is int and v>=0 if dashboard else isinstance(v,int)):counters[k]+=v
    a['seven_day_counters']=dict(counters)
    from .holds043b import summarize as summarize_holds
    groups=JobCandidate.objects.filter(review_status__in=['pending','auto_excluded']).order_by().values('review_status','description').annotate(n=Count('pk')).values_list('review_status','description','n')
    if dashboard:
        from django.db.models.functions import Substr
        # Parse only the short persisted reason header, never transfer full descriptions.
        candidates=JobCandidate.objects.filter(review_status__in=['pending','auto_excluded']).order_by('pk')
        rows=list(candidates.annotate(reason_header=Substr('description',1,180)).values_list('review_status','reason_header')[:HOLD_LIMIT+1])
        a['hold_window']={'examined':min(len(rows),HOLD_LIMIT),'truncated':len(rows)>HOLD_LIMIT,'total_records':candidates.count()}
        groups=((status,desc,1) for status,desc in rows[:HOLD_LIMIT])
    a['hold_breakdown']=summarize_holds(groups)
    recovery=MaintenanceRun.objects.filter(task='gigs044_recovery',finished_at__isnull=False).order_by('-pk').first()
    a['recovery044']=(recovery.details or {}).get('counters',{}) if recovery else {}
    sanitation=MaintenanceRun.objects.filter(task='gigs045_sanitation',finished_at__isnull=False).order_by('-pk').first()
    a['sanitation045']=(sanitation.details or {}).get('counters',{}) if sanitation else {}
    a['sanitation_status045']=sanitation.status if sanitation else 'not_run'
    a['sanitation_at045']=sanitation.finished_at.isoformat() if sanitation else None
    a['sanitation_error045']=(sanitation.details or {}).get('error','') if sanitation else ''
    state=settings_now();a['recovery']=plan(a.get('active_qualifying_distinct',a['active_paid_distinct']),state['target'],state['limit'],a['approved_sources'],counters['raw'],counters['published'])
    a['autonomy042']=autonomy_status()
    last=MaintenanceRun.objects.filter(task=TASK).order_by('-pk').first()
    a['last_intelligence_run']=last.finished_at.isoformat() if last and last.finished_at else None
    worker_interval=0.25 if a.get('active_qualifying_distinct',a['active_paid_distinct'])<1000 else 0.5 if a.get('active_qualifying_distinct',a['active_paid_distinct'])<state['target'] else 1
    a['next_due']=(last.finished_at+timedelta(hours=worker_interval)).isoformat() if last and last.finished_at else None
    a['inventory_target_met']=a.get('active_qualifying_distinct',a['active_paid_distinct'])>=1000
    a['performance046']='target_achieved' if a['inventory_target_met'] else 'underperforming'
    a['experience_target_met']=a.get('active_unpaid_remote',0)>=500
    latest_ingestion=MaintenanceRun.objects.filter(task='gigs036',finished_at__isnull=False).order_by('-pk').first()
    a['last_ingestion046']=(latest_ingestion.details or {}).get('counters',{}) if latest_ingestion else {}
    a['net_primary_growth046']=(latest_ingestion.details or {}).get('net_primary_growth') if latest_ingestion else None
    from .employers046 import snapshot,bottlenecks
    if dashboard:
        from .employers046 import directory,registry_rows
        rows=list(registry_rows(limit=DASHBOARD_LIMIT+1));a['employer_directory_window']={'examined':min(len(rows),DASHBOARD_LIMIT),'truncated':len(rows)>DASHBOARD_LIMIT}
        a['employer_directory046']=directory(rows[:DASHBOARD_LIMIT])
    else:a['employer_directory046']=snapshot()
    a['bottlenecks046']=bottlenecks(a['last_ingestion046']) if not dashboard or a['last_ingestion046'] else []
    from .queue047 import recommend, cycle_plan
    a['adaptive_actions047']=recommend(a['hold_breakdown'],a['last_ingestion046'])
    a['assessment047']={k.removeprefix('evidence047_'):v for k,v in counters.items() if k.startswith('evidence047_')}
    from .metrics055 import recovery_metrics
    a['recovery_metrics055']=recovery_metrics(recovery.details if recovery else None)
    a['recovery_assessed047']=a['recovery_metrics055']['assessed']
    from .recruitment055j import funnel
    from .worker_progress055j import worker_progress
    a['funnel055j']=funnel(a['last_ingestion046'])
    a['worker_progress055j']=worker_progress(MaintenanceRun.objects.filter(task='gigs042_worker').order_by('-pk').first())
    from .heartbeat055k import status as heartbeat_status
    a['heartbeat055k']=heartbeat_status(MaintenanceRun.objects.filter(task='gigs042_worker').order_by('-pk').first(),timezone.now())
    from .semantics047 import VERSION
    a['policy047']=VERSION
    a['cycle_plan047']=cycle_plan(a['hold_breakdown'],a['last_ingestion046'],a['active_qualifying_distinct'])
    latest_recovery=MaintenanceRun.objects.filter(task='gigs044_recovery',finished_at__isnull=False).order_by('-pk').first()
    a['backlog_recovery_r81']=(latest_recovery.details or {}).get('counters',{}) if latest_recovery else {}
    a['backlog_recovery_r81_at']=latest_recovery.finished_at.isoformat() if latest_recovery else None
    completed=MaintenanceRun.objects.filter(task=TASK,finished_at__isnull=False).order_by('-pk').first()
    a['employer_registry046c']=(completed.details or {}).get('employer_registry046c',{}) if completed else {}
    discovery=MaintenanceRun.objects.filter(task='gigs039_discovery',finished_at__isnull=False).order_by('-pk').first()
    a['parallel_search_waves046c']=(discovery.details or {}).get('search',{}).get('parallel_search_waves',0) if discovery else 0
    a['discovery_target_met']=a['registered_sources']>=780
    from .discover036 import TASK as SEARCH_TASK
    a['search_provider_health']={}
    for provider in ('tavily','exa','brave'):
        recent=MaintenanceRun.objects.filter(task=SEARCH_TASK,details__provider=provider,started_at__gte=timezone.now()-timedelta(days=1))
        latest=recent.order_by('-pk').first()
        a['search_provider_health'][provider]={'attempts_24h':recent.count(),'successful_24h':recent.filter(status='success').count(),'failed_24h':recent.filter(status='failed').count(),'last_status':latest.status if latest else None,'last_error':latest.details.get('error') if latest else None,'last_http_status':latest.details.get('http_status') if latest else None}
    if dashboard:
        from cwic.models import ResourceAdmissionR119
        from cwic.career_ai_r139 import enabled
        from cwic.career_ai_rules_r139 import RESERVE_SECONDS
        day=int(now.timestamp())//86400
        meters=dict((key,(window,amount)) for key,window,amount in ResourceAdmissionR119.objects.filter(key__in=['career-model-seconds-r139:gigs','career-model-seconds-r139:opportunities']).values_list('key','window','reserved_bytes'))
        a['optional_processing']={lane:optional_meter(enabled(),day,*meters.get('career-model-seconds-r139:'+lane,(None,None)),RESERVE_SECONDS) for lane in ('gigs','opportunities')}
        a['backlog_visibility']=backlog_visibility(latest_recovery.details if latest_recovery else None)
        a['backlog_visibility_at']=a['backlog_recovery_r81_at']
        a['backlog_visibility_status']=latest_recovery.status if latest_recovery else 'not_recorded'
        a['optional_evidence_recovery_events']=measured(mapping(a['last_ingestion046']).get('career_ai_evidence_recovered_r139'))
        legacy=MaintenanceRun.objects.filter(task='gigs_r101_legacy_scan',status='success',finished_at__isnull=False).order_by('-pk').first()
        a['legacy_scan']={key:measured(mapping(legacy.details if legacy else None).get(key)) for key in ('scanned','queued','reopened','invalid_urls','cursor','legacy_active_missing_evidence')}
        a['legacy_scan_at']=legacy.finished_at.isoformat() if legacy else None
        a['candidate_states']=dict(JobCandidate.objects.order_by().values('review_status').annotate(n=Count('pk')).values_list('review_status','n'))
        a['stored_job_states']=JobOpportunity.objects.aggregate(expired_deadline=Count('pk',filter=Q(deadline__lte=now)),reported_closed=Count('pk',filter=Q(reported_closed=True)),nigeria_excluded=Count('pk',filter=Q(nigeria_eligibility_status='excluded')),stored_active=Count('pk',filter=Q(active=True)),ever_published=Count('pk',filter=Q(published_at__isnull=False)))
        a['ingestion_at']=latest_ingestion.finished_at.isoformat() if latest_ingestion else None
        # These counts are from a bounded current view and historical event snapshots, not costs or scheduler guarantees.
        if a['dashboard_window']['truncated']:
            a['next_due']=None  # incomplete sample cannot establish the engine's due calculation
            a['performance046']='target_achieved_in_window' if a['active_qualifying_distinct']>=1000 else 'not_established'
            a['shortfall_1000']=None if a['active_qualifying_distinct']<1000 else 0
    return a

def weak_categories(a):
    groups={'customer support':('operations','it-support'),'technical support':('it-support',),'virtual assistant administration':('operations',),'accounting finance':('accounting','finance'),'marketing social media':('marketing','communications'),'design writing translation':('arts','writing','language-services'),'AI data annotation evaluation':('data-support',),'research education tutoring':('research','education','tutoring'),'engineering agriculture environment':('engineering','agriculture','environment'),'software developer QA testing':('software','software-testing'),'paid internship graduate trainee':('technical','research','engineering'),'NGO operations':('ngo-programmes','operations')}
    counts={r['categories__slug']:r['count'] for r in a['category_counts']}
    return sorted(CATEGORIES,key=lambda cat:sum(counts.get(k,0) for k in groups[cat]))

def tick(force=False,budget=50,progress=None):
    from .legacy_fence_r98 import worker_lock
    with worker_lock() as held:
        if not held:return {'worker_busy':True,'deferred':True}
        return _tick_claimed(force,budget,progress)


def _tick_claimed(force=False,budget=50,progress=None):
    from accounts.worker_run056y import WorkerStop
    progress = progress or (lambda stage: None)
    progress('initialization')
    now=timezone.now();state=settings_now()
    if state['paused']:return {'paused':True}
    before=summary();last=MaintenanceRun.objects.filter(task=TASK,finished_at__isnull=False).order_by('-pk').first()
    requested=MaintenanceRun.objects.filter(task='gigs035_control',details__action='refresh').order_by('-pk').first()
    # A policy upgrade must not wait for the previous version's ordinary tick cadence.
    force=force or bool(last and (last.details or {}).get('after',{}).get('policy047')!=before['policy047']) or bool(requested and (not last or requested.started_at>last.started_at))
    # Frequent portable service polling must not perform expensive network recovery before due time.
    interval=0.25 if before.get('active_qualifying_distinct',0)<1000 else 0.5 if before.get('active_qualifying_distinct',0)<before['recovery']['target'] else 1
    if not force and last and last.finished_at>now-timedelta(hours=interval):
        return {'not_due':True,'next_due':(last.finished_at+timedelta(hours=interval)).isoformat()}
    from .growth039 import discovery_due, run_discovery
    progress('legacy_evidence_queue')
    from .legacy055k import prepare
    legacy_report=prepare()
    progress('independent_vacancy_recovery')
    from .recovery044 import run as recover
    from .queue047 import cycle_plan
    allocation=before.get('cycle_plan047') or cycle_plan(before.get('hold_breakdown',{}),before.get('last_ingestion046',{}),before.get('active_qualifying_distinct',0))
    try:recovery_report=recover(budget,seconds=allocation['pre_seconds'],request_cap=allocation['pre_requests'],source_limit=allocation['pre_sources'])
    except WorkerStop:raise
    except Exception as exc:recovery_report={"failed":True,"error":type(exc).__name__}
    progress('inventory_sanitation')
    from .lifecycle045 import run as sanitize
    sanitation_report=sanitize()
    progress('discovery')
    search_report=run_discovery(before,force) if discovery_due(before,force) else {'not_due':True}
    # Auto-qualify supported public APIs on every worker tick, including ticks
    # that do not need a full vacancy refresh. New sources can be activated and
    # ingested in this same run; unsupported sources are discovery-only.
    progress('source_qualification')
    from . import aggregators043a as agg
    from .qualification_db056z import write
    progress('source_qualification_seed')
    write(agg.seed)
    source_report=auto_approve_public_sources(batch=max(40,min(100,state.get('limit',40)*2)),progress=progress)
    interval=0.25 if before.get('active_qualifying_distinct',before['active_paid_distinct'])<1000 else 0.5 if before.get('active_qualifying_distinct',before['active_paid_distinct'])<before['recovery']['target'] else 1
    newly_approved=source_report.get('approved',0)+source_report.get('connected_empty',0)+search_report.get('validation',{}).get('licensed_approved',0)
    if not force and not newly_approved and last and last.finished_at>now-timedelta(hours=interval):
        return {'not_due':True,'next_due':(last.finished_at+timedelta(hours=interval)).isoformat(),'search':search_report,'source_approval':source_report}
    event=MaintenanceRun.objects.create(task=TASK,details={'before':before})
    try:
        p=before['recovery'];details={'before':before}
        details['legacy055k']=legacy_report
        details['discovery']=search_report
        details['source_approval']=source_report
        details['independent_recovery']=recovery_report
        details['cycle_plan047']=allocation
        details['sanitation']=sanitation_report
        # Immediate same-tick publication: run ingestion after source activation.
        progress('vacancy_ingestion')
        details['ingestion']=run(p['batch'],force,budget)
        if not settings_now()['paused'] and allocation['post_enabled']:
            progress('historical_recovery_continuation047')
            try:
                continuation=recover(budget,seconds=allocation['post_seconds'],request_cap=allocation['post_requests'],source_limit=allocation['post_sources'])
                details['recovery_continuation047']=continuation
            except WorkerStop:raise
            except Exception as exc:details['recovery_continuation047']={'failed':True,'error':type(exc).__name__}
        progress('source_health')
        from .autonomy_policy042 import PUBLIC_API_POLICIES
        qualified=dict(JobOpportunity.objects.filter(active=True,verification036__evidence__http_verified=True).filter(Q(paid_confirmed=True)|Q(verification036__evidence__compensation_status='undisclosed')).values('source_id').annotate(n=Count('pk')).values_list('source_id','n'))
        for src in JobSource.objects.filter(enabled=True,distribution_permitted=True,terms_checked_at__isnull=False).iterator(chunk_size=100):
            ev,_=SourceEvidence037.objects.get_or_create(source=src)
            if src.last_error and src.last_error != 'Partial response':
                # A failed fetch is health telemetry, not revocation of access rights.
                # Existing per-source ingestion backoff handles retries; permission expiry
                # and explicit access checks still prevent unauthorized publication.
                ev.status='degraded'
                ev.last_error=src.last_error
            elif src.last_success and ev.status != 'disabled':
                ev.status='operational'
                ev.last_error=src.last_error
                if src.access_method in PUBLIC_API_POLICIES:
                    ev.details={**(ev.details or {}),'auto_approval_failures':0}
            ev.qualified_count=qualified.get(src.pk,0);ev.save(update_fields=['status','last_error','details','qualified_count'])
        progress('inventory_audit')
        from .employers046 import refresh_registry
        # Optional derived directory never blocks vacancy publication.
        try:details['employer_registry046c']=refresh_registry()
        except Exception as exc:details['employer_registry046c']={'error':type(exc).__name__}
        details['after']=summary()
        if not MaintenanceRun.objects.filter(task='gigs037_weekly_report',finished_at__gte=now-timedelta(days=7)).exists():
            MaintenanceRun.objects.create(task='gigs037_weekly_report',status='success',finished_at=timezone.now(),details=details['after'])
        event.details=details;event.status='partial' if details['ingestion'].get('counters',{}).get('failed_sources') or source_report.get('failed') or source_report.get('deferred_scan') or source_report.get('cleanup_deferred') or recovery_report.get('failed') or sanitation_report.get('errors') or details.get('recovery_continuation047',{}).get('failed') or details.get('recovery_continuation047',{}).get('source_errors') else 'success'
    except Exception as exc:
        from accounts.worker_run056y import WorkerStop
        event.status='interrupted' if isinstance(exc,WorkerStop) else 'failed';event.details={'error':type(exc).__name__,'source_approval':source_report};raise
    finally:event.finished_at=timezone.now();event.save()
    return event.details
