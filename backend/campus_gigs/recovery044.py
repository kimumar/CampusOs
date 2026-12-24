"""047 policy-aware recovery: source-scoped durable queues, independent ATS preparation,
actual committed assessment checkpoints, and short source-level backoff for no progress.
Existing worker lock serializes writes; external provider rate limits remain intact.
"""
from collections import Counter, defaultdict
from datetime import timedelta
from time import monotonic
from django.utils import timezone
from django.db.models import Q
from .models import MaintenanceRun, JobSource, JobCandidate
from .holds043b import stored_reason, RECOVERABLE
from .automation_control035 import settings_now
from .engine036 import refresh, publish_prepared, config, FEEDS
from .adapters036 import hosts_for
from .automation035 import ADAPTERS
from .licensed040 import PROVIDER as LICENSED
from .aggregators043a import PROVIDERS
from .parallel046 import batches, PARALLEL_PROVIDERS
from .queue047 import PRIORITY
from accounts.worker_run056y import checkpoint, WorkerStop
from .semantics047 import VERSION
from .metrics055 import reason_totals
from .backlog_rules_r81 import URGENT, unchanged_retry_due, source_selection_cap
TASK='gigs044_recovery'
ATTEMPT='gigs045_recovery_attempt'
SUPPORTED=set(ADAPTERS)|FEEDS|{LICENSED}|set(PROVIDERS)

def candidate_lane(c):
    if c.review_status=='discarded045':
        if c.description.startswith(('unpaid:','senior_title:','experience_over_two_years:')):return 3
        return None
    if c.review_status not in ('pending','auto_excluded'):return None
    reason=stored_reason(c.description)
    if c.review_status=='pending' and reason in RECOVERABLE:return 0
    if c.review_status=='pending' and reason=='unclassified_legacy':return 1
    if reason in ('senior_title','experience_over_two_years'):return 2
    if reason=='unpaid' and c.review_status=='auto_excluded':return 3
    # Confirmed closure, fees and geographic exclusions are not routine recovery work.
    # Normal fresh-source ingestion can still reassess changed listings.
    return None

def attempt_history(now):
    recent=set(); source_attempts={}; checkpoints={}; selections=defaultdict(set); held=defaultdict(list)
    for run in MaintenanceRun.objects.filter(task=ATTEMPT,finished_at__gte=now-timedelta(days=7)).order_by('-pk').iterator(chunk_size=100):
        data=run.details or {};sid=data.get('source_id')
        if sid not in source_attempts:source_attempts[sid]=run
        if run.finished_at>=now-timedelta(days=1):
            selections[sid].update(pk for pk in data.get('candidate_ids',[]) if type(pk) is int)
        if data.get('policy047')==VERSION:
            for item in data.get('hold_observations_r81',[]):
                if isinstance(item,list) and len(item)==2 and type(item[0]) is int and isinstance(item[1],str):held[item[0]].append((item[1],run.finished_at))
        if sid not in checkpoints and 'checkpoint' in data:checkpoints[sid]=data['checkpoint']
        # Old selected IDs are not proof of an actual 047 assessment. Only committed IDs count.
        if data.get('policy047')==VERSION and run.finished_at>=now-timedelta(hours=6):
            recent.update(pk for pk in data.get('assessed_candidate_ids047',[]) if type(pk) is int)
    return recent,source_attempts,checkpoints,selections,held

def run(budget=50,batch=5000,source_limit=100,seconds=720,request_cap=1600):
    now=timezone.now();stats=Counter(published=0,selected=0,attempted_candidates=0,source_errors=0,assessed_candidates047=0,recently_assessed_r81=0,unchanged_hold_cooldown_r81=0,reattempted_with_prior_attempt_24h_r243=0);start=monotonic()
    if settings_now()['paused']:return {'paused':True}
    recent,attempts,checkpoints,previous_selected,held=attempt_history(now)
    sources={s.name:s for s in JobSource.objects.filter(enabled=True,distribution_permitted=True,terms_checked_at__isnull=False,access_method__in=SUPPORTED).exclude(evidence037__permission_expires__lte=now)}
    qs=JobCandidate.objects.filter(source_name__in=list(sources)).filter(Q(review_status__in=['pending','auto_excluded'])|Q(review_status='discarded045',description__startswith='unpaid:')|Q(review_status='discarded045',description__startswith='senior_title:')|Q(review_status='discarded045',description__startswith='experience_over_two_years:'))
    from .backlog_cursor_r101 import window_size,cursor_value,next_cursor
    limit=window_size(batch)
    previous=MaintenanceRun.objects.filter(task=TASK,finished_at__isnull=False,status__in=['success','partial']).order_by('-pk').first()
    cursor=cursor_value((previous.details or {}).get('scan_cursor_r101')) if previous else 0
    scan=qs.filter(pk__gt=cursor)
    groups=defaultdict(list);lanes=[[],[],[],[]];scanned=[]
    for c in scan.only('pk','source_name','source_id','application_url','review_status','description').order_by('pk')[:limit].iterator(chunk_size=500):
        checkpoint();scanned.append(c.pk)
        if not c.application_url and sources[c.source_name].access_method=='himalayas':continue
        lane=candidate_lane(c)
        if lane is None:continue
        reason=stored_reason(c.description)
        if c.pk in recent:
            stats['recently_assessed_r81']+=1;continue
        observations=held.get(c.pk,[])
        if observations and observations[0][0]==reason:
            streak=0
            for old_reason,_ in observations:
                if old_reason!=reason:break
                streak+=1
            if unchanged_retry_due(streak,observations[0][1])>now:
                stats['unchanged_hold_cooldown_r81']+=1;continue
        lanes[lane].append(c)
    stats['eligible_backlog047']=sum(map(len,lanes))
    stats['scan_rows_r101']=len(scanned);stats['scan_more_r101']=int(len(scanned)==limit)
    stats['unreviewed_scan_scope_r101']=qs.count()
    next_scan=next_cursor(scanned,limit)
    # Rotate away from the last selected-but-unresolved IDs on each source.
    from .recruitment055j import merge_recovery,recovery_priority
    history=merge_recovery([(r.details or {}).get('outcomes055j',{}) for r in attempts.values()])
    for i,lane in enumerate(lanes):
        lane.sort(key=lambda c:(c.pk in previous_selected.get(sources[c.source_name].pk,set()),recovery_priority(stored_reason(c.description),PRIORITY,history) if i==0 else 0,c.pk))
    # Ratio 4:2:1:1 rather than spending equal resources on hard exclusions.
    from collections import deque
    from .career_scale_r80 import fair_sources
    def source_rank(name):
        old=attempts.get(sources[name].pk)
        return old.finished_at.timestamp() if old and old.finished_at else 0
    urgent=[c for lane in lanes[:2] for c in lane if stored_reason(c.description) in URGENT]
    ordinary=[c for c in lanes[0] if stored_reason(c.description) not in URGENT]
    legacy=[c for c in lanes[1] if stored_reason(c.description) not in URGENT]
    pending=[deque(fair_sources(x,lambda c:c.source_name,source_rank)) for x in (urgent,ordinary,legacy,lanes[2],lanes[3])]
    order=(0,1,0,1,1,1,1,2,3,4)
    while any(pending) and stats['selected']<batch:
        for lane in order:
            if not pending[lane] or stats['selected']>=batch:continue
            c=pending[lane].popleft();src=sources[c.source_name];old=attempts.get(src.pk)
            if old:
                if old.status=='failed' and old.finished_at>=now-timedelta(hours=1):continue
                if src.access_method in PROVIDERS and old.finished_at>=now-timedelta(hours=PROVIDERS[src.access_method]['interval']):continue
                if (old.details or {}).get('policy047')==VERSION and not (old.details or {}).get('assessed_candidate_ids047') and old.finished_at>=now-timedelta(minutes=20):continue
            if len(groups)>=source_limit and c.source_name not in groups:continue
            if len(groups[c.source_name])>=source_selection_cap(budget):continue
            groups[c.source_name].append(c);stats['selected']+=1
    reason_metrics=[]
    outcome_metrics=[]
    from .qualification_db056z import write
    event=write(lambda: MaintenanceRun.objects.create(task=TASK,details={'stage':'rechecking','counters':dict(stats),'scan_start_r101':cursor}))
    def host(name):
        src=sources[name]
        if src.access_method not in PARALLEL_PROVIDERS:return None
        try:return next(iter(hosts_for(config(src))))
        except (ValueError,TypeError,KeyError):return None
    try:
        for wave in batches(sorted(groups,key=source_rank),host):
            checkpoint()
            if settings_now()['paused'] or monotonic()-start>=seconds:break
            remaining=request_cap-stats['requests']-stats['failed_request_reserve047']
            if remaining<4:break
            wave=wave[:max(1,remaining//4)]
            per=min(100,max(12,budget),remaining//(2*len(wave)))
            allow=settings_now().get('allow_potential',True)
            def selected(name):return {c.source_id for c in groups[name]}
            # Same durable admission path as normal discovery. Never send a
            # DB-writing preparation routine to a read-only child process.
            outcomes=((name,None,None) for name in wave)
            try:
                for name,prepared,error in outcomes:
                    checkpoint()
                    if settings_now()['paused']:break
                    if monotonic()-start>=seconds and prepared is None:break
                    src=sources[name];candidates=groups[name];ids=selected(name)
                    stats['sources_attempted']+=1;stats['attempted_candidates']+=len(candidates)
                    attempt=MaintenanceRun.objects.create(task=ATTEMPT,details={'source_id':src.pk,'candidate_ids':[c.pk for c in candidates],'policy047':VERSION,'assessed_candidate_ids047':[]})
                    # Prior source-attempt selections are evidence of a prior recorded attempt, not proof of assessment or a provider request.
                    stats['reattempted_with_prior_attempt_24h_r243']+=sum(c.pk in previous_selected.get(src.pk,set()) for c in candidates)
                    try:
                        if error is not None:raise error
                        result=publish_prepared(src,prepared) if prepared is not None else refresh(src,request_budget=per,allow_potential=allow,recovery_ids=[c.source_id for c in candidates],recovery_records={c.source_id:c.application_url for c in candidates if c.application_url},recovery_checkpoint=checkpoints.get(src.pk))
                        cp=result.pop('recovery_checkpoint',None)
                        if cp is not None:attempt.details['checkpoint']=cp
                        completed=set(result.pop('assessed_ids047',[]));actual=[c.pk for c in candidates if c.source_id in completed]
                        attempt.details['assessed_candidate_ids047']=actual
                        stats['assessed_candidates047']+=len(actual);stats.update({k:v for k,v in result.items() if type(v) is int});attempt.status='success'
                    except WorkerStop:
                        attempt.status='interrupted';raise
                    except Exception as exc:
                        stats['source_errors']+=1;stats['failed_request_reserve047']+=2*per;attempt.status='failed';attempt.details['error']=type(exc).__name__
                        from .autonomy_policy042 import explicit_access_denial
                        if explicit_access_denial(exc):JobSource.objects.filter(pk=src.pk).update(enabled=False,distribution_permitted=False)
                    finally:
                        reason_map=defaultdict(Counter)
                        assessed=set(attempt.details.get('assessed_candidate_ids047',[]))
                        for candidate in candidates:
                            key=stored_reason(candidate.description)
                            reason_map[key]['selected']+=1
                            reason_map[key]['assessed']+=int(candidate.pk in assessed)
                        attempt.details['reason_metrics055']={k:dict(v) for k,v in reason_map.items()}
                        reason_metrics.append(attempt.details)
                        from .recruitment055j import recovery_outcomes
                        committed=set(attempt.details.get('assessed_candidate_ids047',[]))
                        state_rows=list(JobCandidate.objects.filter(pk__in=committed).values_list('pk','review_status','description'))
                        states={pk:state for pk,state,_ in state_rows}
                        attempt.details['hold_observations_r81']=[[pk,stored_reason(desc)] for pk,state,desc in state_rows if state=='pending']
                        attempt.details['outcomes055j']=recovery_outcomes([(c.pk,stored_reason(c.description)) for c in candidates],committed,states)
                        outcome_metrics.append(attempt.details['outcomes055j'])
                        attempt.finished_at=timezone.now();attempt.save(update_fields=['status','finished_at','details'])
                    event.details={'counters':dict(stats),'stage':'rechecking'};event.save(update_fields=['details'])
            finally:
                if hasattr(outcomes,'close'):outcomes.close()
        if stats['selected'] and not stats['assessed_candidates047']:stats['no_progress_r101']=1
        event.status='partial' if stats['source_errors'] or stats['no_progress_r101'] else 'success'
    except Exception as exc:
        event.status='interrupted' if isinstance(exc,WorkerStop) else 'failed';raise
    finally:
        stats['unattempted_selected']=max(0,stats['selected']-stats['assessed_candidates047'])
        from .recruitment055j import merge_recovery
        event.finished_at=timezone.now();event.details={'counters':{**dict(stats),'reason_metrics055':reason_totals(reason_metrics),'outcomes055j':merge_recovery(outcome_metrics)},'stage':'completed','policy047':VERSION,'scan_cursor_r101':next_scan if event.status in ('success','partial') else cursor};write(lambda:event.save(update_fields=['details','status','finished_at']))
    return {**dict(stats),'outcomes055j':merge_recovery(outcome_metrics)}
