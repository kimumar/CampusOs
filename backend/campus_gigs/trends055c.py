from datetime import timedelta
from django.utils import timezone
from .models import MaintenanceRun
from .metrics055 import observed_trend

def trends(now=None):
    now=now or timezone.now();result={}
    for days in (7,30):
        q=MaintenanceRun.objects.filter(task='gigs042_worker',finished_at__gte=now-timedelta(days=days),finished_at__lte=now,details__inventory055c__active_qualifying_distinct__isnull=False).filter(status__in=['success','partial'])
        count=q.count();first=q.order_by('finished_at','pk').first();last=q.order_by('-finished_at','-pk').first()
        samples=[(row.finished_at.isoformat(),row.details['inventory055c']) for row in (first,last) if row is not None]
        if count==1:samples=samples[:1]
        result[days]=observed_trend(samples);result[days]['samples']=count
    return result
