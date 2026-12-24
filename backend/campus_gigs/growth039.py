"""Independent discovery cadence and factual lead seeding. Leads never count as jobs."""
import hashlib,json
from datetime import timedelta
from django.utils import timezone
from .models import MaintenanceRun,JobCandidate
from .search038 import vacancy_link
from .strategy037 import discovery_interval_minutes
TASK='gigs039_discovery'

def import_link_leads(path):
    n=0
    if not path.is_file():return {'seed_links_added':0}
    for row in json.loads(path.read_text())['links']:
        link=vacancy_link(row['url'])
        if not link:continue
        _,created=JobCandidate.objects.get_or_create(source_name='Search lead: '+link['name'],source_id=hashlib.sha256(link['url'].encode()).hexdigest(),defaults={'employer':link['name'],'title':row['title'][:240],'application_url':link['url'],'review_status':'search_lead'})
        n+=created
    return {'seed_links_added':n}

def discovery_due(before,force=False):
    if force:return True
    last=MaintenanceRun.objects.filter(task=TASK,finished_at__isnull=False).order_by('-pk').first()
    return not last or last.finished_at<=timezone.now()-timedelta(minutes=discovery_interval_minutes(before.get('active_qualifying_distinct',before['active_paid_distinct']),before['recovery']['target']))

def run_discovery(before,force=False):
    from .intelligence037 import register_and_validate,weak_categories
    from .discover036 import discover_rotating
    from .automation_control035 import settings_now
    event=MaintenanceRun.objects.create(task=TASK)
    details={}
    from accounts.worker_run056y import checkpoint,WorkerStop
    try:
        if not settings_now()['paused']:
            checkpoint()
            from .source_registry035 import register_leads
            from .career_targets_r80 import BOARD_LEADS
            details['researched_board_leads_r80']=register_leads(BOARD_LEADS,False)
            try:details['validation']=register_and_validate(min(40,max(12,before['recovery']['discovery_batch'])))
            except WorkerStop:raise
            except Exception as exc:details['validation_error']=type(exc).__name__
        if not settings_now()['paused']:
            try:
                critical=before.get('active_qualifying_distinct',0)<250
                expand=any(x in before.get('bottlenecks046',[]) for x in ('expand_employer_inventory','explore_new_employers'))
                details['search']=discover_rotating(weak_categories(before),per_tick=32 if critical or expand else 20 if before.get('active_qualifying_distinct',0)<1000 else 4)
            except WorkerStop:raise
            except Exception as exc:details['search_error']=type(exc).__name__
        if not settings_now()['paused']:
            try:
                from .employer_expansion055j import expand
                details['employer_expansion055j']=expand(limit=30 if before.get('active_qualifying_distinct',0)<250 else 20 if before.get('active_qualifying_distinct',0)<1000 else 4,seconds=120)
            except WorkerStop:raise
            except Exception as exc:details['employer_expansion_error']=type(exc).__name__
        event.status='partial' if any(k.endswith('_error') for k in details) or details.get('employer_expansion055j',{}).get('errors') else 'success'
    except WorkerStop:
        event.status='interrupted';raise
    finally:
        event.details=details;event.finished_at=timezone.now();event.save()
    return details
