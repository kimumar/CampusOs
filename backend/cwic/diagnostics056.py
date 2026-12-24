"""Local resource samples and centralized exception counts; no remote probing."""
import os, shutil, time
from datetime import timedelta
from django.conf import settings
from django.db import connection, DatabaseError
from django.utils import timezone
from .recovery056 import cycle_health
from .operations_intelligence056 import event_health, governance_health, CONSUMER
from .models import TaskRecovery056, ReplayApproval056, EventDelivery056, GovernanceRequest, Report, PayoutApproval055m, ProviderCase055l, SecurityIncident
from .operations_rules056 import OBSERVED_KINDS


def local_resources():
    result={'cpu_count':os.cpu_count(),'load_1m':None,'host_memory_available_mib':None,'host_memory_total_mib':None,'disk_free_mib':None,'database_read_ms':None}
    try:result['load_1m']=round(os.getloadavg()[0],2)
    except (AttributeError,OSError):pass
    try:
        with open('/proc/meminfo',encoding='ascii') as f:
            data={line.split(':',1)[0]:int(line.split()[1]) for line in f if line.startswith(('MemAvailable:','MemTotal:'))}
        result['host_memory_available_mib']=data['MemAvailable']//1024;result['host_memory_total_mib']=data['MemTotal']//1024
    except (OSError,ValueError,KeyError,IndexError):pass
    try:result['disk_free_mib']=shutil.disk_usage(settings.BASE_DIR).free//1048576
    except OSError:pass
    try:
        start=time.monotonic()
        with connection.cursor() as cursor:cursor.execute('SELECT 1');cursor.fetchone()
        result['database_read_ms']=round((time.monotonic()-start)*1000,2)
    except DatabaseError:pass
    from .resource_rules056 import cgroup_metrics
    result.update(cgroup_metrics())
    from .pressure_r116 import cpu_pressure,host_memory_percent
    result.update(cpu_pressure_avg10=cpu_pressure(),host_memory_used_percent=host_memory_percent())
    return result


def approval_counts():
    return {'payouts':PayoutApproval055m.objects.filter(state__in=['approved','provider_verified']).count(),
            'provider_cases':ProviderCase055l.objects.filter(status__in=['review','manual']).count(),
            'governance':GovernanceRequest.objects.filter(status='pending').count(),
            'reports':Report.objects.filter(resolved=False).count(),
            'incidents':SecurityIncident.objects.filter(status__in=['open','reviewing']).count(),
            'dead_receipts':EventDelivery056.objects.filter(status='dead').count()}


def replay_candidates():
    return EventDelivery056.objects.filter(consumer=CONSUMER,status='dead',event__version=1,event__kind__in=OBSERVED_KINDS,replayapproval056__isnull=True).select_related('event').order_by('pk')


def diagnostic_snapshot(now=None):
    now=now or timezone.now()
    from campus_gigs.models import MaintenanceRun, JobSource
    from campus_gigs.heartbeat055k import status
    from .models import OpportunitySource
    from .finance_health056 import diagnostics
    from accounts.models import SupportTicket
    from .owner_metrics055c import owner_metrics
    from .operations_intelligence056 import task_health
    from .release_gate056 import observed_status
    worker=MaintenanceRun.objects.filter(task='gigs042_worker').order_by('-pk').first()
    return {'release_gate':observed_status(now),'autopilot':cycle_health(now),'gigs':status(worker,now),'resources':local_resources(),
            'events':event_health(now),'governance':governance_health(now),'finance':diagnostics(),
            'approvals':approval_counts(),'tasks':task_health(now),'budget':owner_metrics(now)['budget'],
            'support_older_7_days':SupportTicket.objects.filter(is_resolved=False,created_at__lt=now-timedelta(days=7)).count(),
            'recovery_older_24h':TaskRecovery056.objects.filter(verified_at__isnull=True,observed_at__lt=now-timedelta(hours=24)).count(),
            'recovery_open':TaskRecovery056.objects.filter(verified_at__isnull=True).count(),
            'recovery_verified':TaskRecovery056.objects.filter(verified_at__isnull=False).count(),
            'replay_pending':ReplayApproval056.objects.filter(verified_at__isnull=True).count(),
            'gigs_source_errors':JobSource.objects.exclude(last_error='').count(),
            'opportunity_sources_unapproved':OpportunitySource.objects.filter(approved=False).count()}
