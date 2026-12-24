"""Existing executive/worker reporting integration. No provider or inference calls."""
from datetime import timedelta
from django.db import transaction
from django.db.models import Count,Q
from django.utils import timezone
from .supervision_rules_r179 import DEFAULT,CATEGORIES,validate,signals,period_keys,budget_status,operational_signals
from . import campaigns_r64 as svc
from .business_m09 import owner
KIND='support_supervision_r179'
MAX_TICKETS=10000

def current():
    row=svc.latest(KIND,'global')
    return (row.pk,validate(row.payload['config'])) if row else (0,validate(DEFAULT))

@transaction.atomic
def publish(actor,expected,config,reason):
    owner(actor);svc.lock();svc.require_revision(svc.latest(KIND,'global'),expected)
    return svc.append(KIND,'global',{'config':validate(config),'reason':reason,'previous_revision':expected},actor)

def support_metrics(now,days=30):
    from .models import SupportTicket
    if type(days) is not int or not 1<=days<=90:raise ValueError('Invalid support window')
    rev,p=current();start=now-timedelta(days=days)
    qs=SupportTicket.objects.filter(created_at__gte=start,created_at__lte=now)
    ids=qs.order_by('-created_at','-pk').values('pk')[:MAX_TICKETS+1]
    truncated=ids.count()>MAX_TICKETS
    q=qs.filter(pk__in=qs.order_by('-created_at','-pk').values('pk')[:MAX_TICKETS])
    summary=q.aggregate(tickets=Count('pk'),resolved=Count('pk',filter=Q(is_resolved=True)),open=Count('pk',filter=Q(is_resolved=False)),open_older_threshold=Count('pk',filter=Q(is_resolved=False,created_at__lt=now-timedelta(hours=p['reminder_hours']))))
    age=q.filter(is_resolved=False).aggregate(under_24h=Count('pk',filter=Q(created_at__gte=now-timedelta(days=1))),one_to_seven_days=Count('pk',filter=Q(created_at__lt=now-timedelta(days=1),created_at__gte=now-timedelta(days=7))),over_seven_days=Count('pk',filter=Q(created_at__lt=now-timedelta(days=7))))
    category=list(q.filter(category__in=CATEGORIES).order_by().values('category').annotate(tickets=Count('pk'),accounts=Count('user_id',distinct=True),open=Count('pk',filter=Q(is_resolved=False))))
    # Compare two equal subwindows inside the same bounded sample. Suppress
    # either small cohort and all trend comparisons when sampling was truncated.
    trend=[]
    if not truncated and days>=2:
        midpoint=now-timedelta(days=days/2)
        trend=list(q.filter(category__in=CATEGORIES).order_by().values('category').annotate(recent=Count('pk',filter=Q(created_at__gte=midpoint)),earlier=Count('pk',filter=Q(created_at__lt=midpoint)),recent_accounts=Count('user_id',distinct=True,filter=Q(created_at__gte=midpoint)),earlier_accounts=Count('user_id',distinct=True,filter=Q(created_at__lt=midpoint))))
        trend=[{k:r[k] for k in ('category','recent','earlier')} for r in trend if r['recent_accounts']>=5 and r['earlier_accounts']>=5]
    # Suppress small category cohorts; totals only include actual recorded sample.
    return {**summary,'window_days':days,'truncated':truncated,'policy_revision':rev,'age_threshold_hours':p['reminder_hours'],'open_age_bands':age,'categories':[x for x in category if x['accounts']>=5],'category_trends':trend,'trend_basis':'Equal subwindows; both cohorts at least five accounts; unavailable if truncated or one-day window','human_escalations':None,'auto_resolved':None,'mean_response_time':None,'resolution_basis':'Legacy resolved flag only; lifecycle/response evidence unavailable until M28','basis':'Bounded latest tickets within requested window; no message content'}

def resources(now):
    from cwic.capacity_m27b import snapshot
    from .ai_transition_r177 import current as ai_current
    v=snapshot();_,policy=ai_current();_,support=current()
    state=budget_status(v['budget'],policy['budget_warning_pct'],policy['budget_critical_pct'])
    lanes=v['lanes']; result={'budget':{k:v['budget'].get(k) for k in ('actual_kobo','committed_kobo','reserved_kobo','projected_kobo','exposure_kobo','remaining_kobo','actual_union_kobo','tracked_pending_kobo','tracked_settled_kobo','observed_at','expires_at','state','admission_allowed')},'budget_state':state,'ceiling_kobo':500000,'resource_state':v['resource_state'],'queue_depth':v['queue_depth'],'model_busy':v['model_busy'],'reserved_seconds':v['reserved_seconds'],'lanes':lanes,'storage':v['storage'],'owner_inference_seconds':0,'support_inference_seconds':0,'meter_basis':'Current UTC-day reservation counters only; owner/support transport blocked during replacement, not measured runtime','measured_spare_seconds':None,'visual_estimated_seconds':None,'visual_workload_bound_seconds':120,'visual_workload_basis':'Existing full-workflow reservation ceiling, not a measured image latency; same shared lane, disabled until acceptance','bandwidth_bytes':None,'cpu_pressure_avg10_pct':None,'ram_percent':None,'generation_enabled':False,'optional_admission':False,'human_escalation_available':True,'owner_daily_configured_seconds':support['owner_daily_optional_seconds'],'support_daily_configured_seconds':support['daily_optional_seconds'],'reason':'Replacement acceptance pending; unknown spare capacity; no optional inference'}
    try:
        from cwic.pressure_r116 import host_memory_percent
        from cwic.effective_pressure_r124 import pressure_scopes
        scopes=pressure_scopes();cpu=[s[3] for s in scopes if s[3] is not None];mem=[s[0] for s in scopes if s[0] is not None];host=host_memory_percent()
        result['cpu_pressure_avg10_pct']=round(max(cpu),2) if cpu else None;result['ram_percent']=round(max([*mem,*([host] if host is not None else [])]),2) if mem or host is not None else None
    except (ValueError,OSError,RuntimeError):pass
    from cwic.models import ResourceAdmissionR119
    hour=int(now.timestamp())//3600;day=int(now.timestamp())//86400
    meters={r.key:r for r in ResourceAdmissionR119.objects.filter(key__in=('optional-response-bytes','r179-owner-inference','r179-support-inference'))}
    def counter(key,window):
        row=meters.get(key)
        return 0 if row is None or row.window<window else row.reserved_bytes if row.window==window and row.reserved_bytes>=0 else None
    result['bandwidth_bytes']=counter('optional-response-bytes',hour)
    result['bandwidth_basis']='Reserved optional response bytes this UTC hour, not actual host egress'
    result['owner_inference_seconds']=counter('r179-owner-inference',day);result['support_inference_seconds']=counter('r179-support-inference',day)
    for lane in lanes.values():
        lane['mean_completed_or_failed_elapsed_ms']=lane['elapsed_ms']//(lane['completed']+lane['failed']) if lane['completed']+lane['failed'] else None
    return result

def safe_report(tool,days,now):
    from .executive_rules_r175 import Request
    from .executive_read_r175 import READERS,ReadBudget
    from django.db import connection,DatabaseError
    from django.core.exceptions import ObjectDoesNotExist
    import json
    # Isolate one unavailable adapter rather than invent zeros or lose all reports.
    try:
        nested=connection.in_atomic_block
        with transaction.atomic():
            if connection.vendor=='postgresql':
                with connection.cursor() as cursor:
                    if not nested:cursor.execute('SET TRANSACTION READ ONLY')
                    cursor.execute("SET LOCAL statement_timeout = '5000ms'")
            budget=ReadBudget(seconds=12,queries=400)
            with connection.execute_wrapper(budget):
                if tool=='resources':
                    data=resources(now);limits=('Owner-attested budget; actual provider costs and verified spare capacity not inferred.',);state='partial'
                else:data,limits,state=READERS[tool](Request(tool,days),now)
                from time import monotonic
                if monotonic()>budget.deadline or len(json.dumps(data,allow_nan=False))>64000:raise ValueError('Bounded report exceeded')
        return {'data':data,'state':state,'limitations':list(limits),'observed_at':now.isoformat()}
    except (ValueError,DatabaseError,ObjectDoesNotExist,KeyError,TypeError,OverflowError,OSError,RuntimeError):
        return {'data':None,'state':'unavailable','observed_at':now.isoformat()}

def latest_supervision():
    from cwic.models import OperationRun
    row=OperationRun.objects.filter(task='briefing').first()
    return row.summary.get('supervision_r179',{}) if row and isinstance(row.summary,dict) else {}

def build_briefing(now=None):
    now=now or timezone.now();prev=latest_supervision();keys=period_keys(now)
    periods={}
    specs={'daily':(('finance',1),('subscriptions',1),('workers',1),('support',1),('security',1),('resources',1)), 'weekly':(('growth',7),('subscriptions',7),('career',7),('academic',7),('ambassadors',7)), 'monthly':(('finance',30),('ambassadors',30),('resources',30),('commercial',30))}
    for k,items in specs.items():
        old=prev.get(k,{})
        existing=old.get('reports',{}) if old.get('period_key')==keys[k] else {}
        reports={tool:existing[tool] if tool in existing and existing[tool].get('state')!='unavailable' else safe_report(tool,days,now) for tool,days in items}
        periods[k]={'period_key':keys[k],'observed_at':old.get('observed_at',now.isoformat()) if existing else now.isoformat(),'basis':'Trailing evidence windows, not closed calendar-period statements; each report retains its own observation timestamp','reports':reports}
    _,p=current();m=support_metrics(now,p['defect_window_days']);prior=prev.get('defect_alert_history',{})
    recurring=signals(m['categories'],p,now,prior) if not m['truncated'] else []
    history={**prior,**{s['fingerprint']:s['last_alert_at'] for s in recurring}}
    return {**periods,'observed_at':now.isoformat(),'recurring_defects':recurring,'defect_alert_history':history,'support':m,'exceptional':exceptional(now,finance_data=(periods['daily']['reports']['finance'].get('data') or {}).get('reconciliation_exceptions',{}),emit=False),'no_automatic_remediation':True}

def exceptional(now=None,finance_data=None,*,emit=True):
    now=now or timezone.now()
    from cwic.models import OperationRun,SecurityIncident
    from cwic.finance_health056 import diagnostics
    from .executive_rules_r175 import numeric_fields
    try:finance=numeric_fields(diagnostics() if finance_data is None else finance_data,('invalid_journal_entries','payments_with_excess_recorded_reversals','bank_lines_with_conflicting_match_routes','missing_receipt_journal','reversal_conflicting_allocation'))
    except (ValueError,KeyError,TypeError):finance=None
    result={'observed_at':now.isoformat(),'worker_failure_records':OperationRun.objects.filter(failures__gt=0).count(),'open_high_security_signals':SecurityIncident.objects.filter(score__gte=8,status__in=('open','reviewing')).count(),'finance_exceptions':finance,'resource':safe_report('resources',1,now)['data'] or {'budget_state':'unavailable_or_blocked','optional_admission':False},'basis':'Observed signals only; owner review required, no root-cause or automatic action'}
    _,p=current();old=OperationRun.objects.filter(task='finance_exception_monitor').values_list('summary',flat=True).first() or {}
    previous=(old.get('supervision_r179') or {}).get('alert_history',{})
    alerts=operational_signals(result,p,now,previous)
    if not emit:
        for alert in alerts:alert['new_alert']=False
    result.update(alerts=alerts,alert_history={**previous,**{a['fingerprint']:a['last_alert_at'] for a in alerts}} if emit else previous)
    return result


def review_queue(actor,now=None):
    owner(actor);now=now or timezone.now();_,p=current()
    from .models import SupportTicket
    from django.db.models import Case,When,Value,IntegerField
    q=SupportTicket.objects.filter(is_resolved=False,created_at__lte=now).annotate(priority=Case(When(category__in=p['priority_categories'],then=Value(0)),default=Value(1),output_field=IntegerField()))
    rows=list(q.order_by('priority','created_at','pk').values('pk','category','created_at','priority','escalated_at')[:50])
    return [{**r,'category':r['category'] if r['category'] in CATEGORIES else 'other'} for r in rows]
