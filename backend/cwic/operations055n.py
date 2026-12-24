from datetime import timedelta
from django.conf import settings
from django.db.models import Count,Q
from django.utils import timezone
from accounts.models import StudentUser,SubscriptionPayment
from .models import OperationRun,SecurityIncident
import shutil

BACKGROUND={'opportunity_eu_funding_discovery','career_broad_search_discovery','knowledge_refresh','career_publisher_directory_discovery','opportunity_source_qualification','worklife_link_health','worklife','opportunities','opportunity_discovery','opportunity_verification','institutional_notice_discovery'}
def priority(name):return -1 if name=='business_policy_consumer_sync_m09' else 2 if name in BACKGROUND else 0 if name.startswith(('finance','bank_','provider_','trust_','reward_capture')) else 1

def resource_summary():
    disk=shutil.disk_usage(settings.BASE_DIR)
    # Conservative configurable discovery pause only; not a global shutdown.
    minimum=512*1024*1024
    from .resource_limits_r98 import optional_resource_check
    pressure=False
    try:optional_resource_check()
    except (OSError,ValueError):pressure=True
    return {'disk_free_bytes':disk.free,'discovery_paused':disk.free<minimum or pressure,'minimum_discovery_free_bytes':minimum,'optional_resource_pressure':pressure}

def executive():
    now=timezone.now();since=now-timedelta(days=30)
    users=StudentUser.objects.filter(is_active=True,email_verified=True,date_joined__gte=since)
    cohort=users.count()
    paid=SubscriptionPayment.objects.filter(user__in=users,verified=True,verified_at__gte=since).values('user_id').distinct().count()
    from .event_delivery056 import summary
    return {'event_delivery':summary(),'resource':resource_summary(),'new_verified_accounts_30d':cohort,'new_verified_accounts_with_payment_30d':paid,
            'cohort_basis':'Currently active verified accounts created within 30 days; distinct accounts with a verified payment within that window. Not renewal or churn.',
            'high_priority_open_incidents':SecurityIncident.objects.filter(score__gte=8,status__in=['open','reviewing']).count(),
            'task_exceptions':list(OperationRun.objects.filter(Q(failures__gt=0)|(Q(next_due__lt=now-timedelta(minutes=15)) & (Q(lease_until__isnull=True)|Q(lease_until__lte=now)))).order_by('-failures','task').values('task','failures','last_error')[:30])}
