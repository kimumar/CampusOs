"""Recover legacy rows without deleting existing jobs or inventing qualification."""
from datetime import timedelta
from django.db.models import Q,Exists,OuterRef
from django.utils import timezone
from .models import JobOpportunity,JobCandidate,MaintenanceRun

def missing_evidence(now=None):
    now=now or timezone.now()
    return (Q(verification036__isnull=True)|Q(verification036__evidence__http_verified__isnull=True)|~Q(verification036__evidence__http_verified=True)|
            Q(verification036__observed_at__lt=now-timedelta(days=14))|Q(verification036__observed_at__gt=now)|
            Q(last_verified__isnull=True)|Q(last_verified__lt=now-timedelta(days=14))|Q(last_verified__gt=now))

def backlog():
    return JobOpportunity.objects.filter(active=True,reported_closed=False,source__enabled=True).filter(missing_evidence())

def prepare(limit=300):
    if type(limit) is not int or not 1<=limit<=1000:raise ValueError('Invalid batch')
    now=timezone.now();existing=JobCandidate.objects.filter(source_name=OuterRef('source__name'),source_id=OuterRef('external_job_id')).exclude(review_status='published')
    qs=backlog().filter(source__distribution_permitted=True,source__terms_checked_at__lte=now).exclude(source__evidence037__permission_expires__lte=now).filter(Q(deadline__isnull=True)|Q(deadline__gt=now)).annotate(queued=Exists(existing)).filter(queued=False).select_related('source').order_by('pk')
    from .safety036 import canonical,checked
    from urllib.parse import urlsplit
    from .backlog_cursor_r101 import cursor_value,next_cursor
    from .qualification_db056z import write
    from accounts.worker_run056y import checkpoint
    previous=MaintenanceRun.objects.filter(task='gigs_r101_legacy_scan',status='success',finished_at__isnull=False).order_by('-pk').first()
    cursor=cursor_value((previous.details or {}).get('cursor')) if previous else 0
    count=0;reopened=0;invalid=0;scanned=[]
    # Cursor commits only after the full bounded page. A stop replays only
    # the unfinished page; candidate uniqueness and owner rejection survive replay.
    for job in qs.filter(pk__gt=cursor)[:limit]:
        checkpoint();scanned.append(job.pk)
        try:
            url=canonical(job.application_url)
            checked(url,{urlsplit(url).hostname})
        except (ValueError,TypeError):invalid+=1;continue
        if not url.startswith('https://') or not urlsplit(url).hostname or urlsplit(url).username or urlsplit(url).password:invalid+=1;continue
        _,new=write(lambda:JobCandidate.objects.get_or_create(source_name=job.source.name,source_id=job.external_job_id,defaults={'title':job.title,'employer':job.employer,'location':job.state or job.city,'application_url':url,'description':'permission_or_description_missing; eligibility: unknown','review_status':'pending'}))
        count+=int(new)
        if not new:
            # Previously published, now invalid/expired evidence. Reopen only that
            # exact automated outcome; never replace an owner rejection or another hold.
            reopened+=write(lambda:JobCandidate.objects.filter(source_name=job.source.name,source_id=job.external_job_id,review_status='published').update(review_status='pending',description='permission_or_description_missing; eligibility: unknown',application_url=url))
    report={'queued':count,'reopened':reopened,'invalid_urls':invalid,'legacy_active_missing_evidence':backlog().count(),'scanned':len(scanned),'cursor':next_cursor(scanned,limit)}
    write(lambda:MaintenanceRun.objects.create(task='gigs_r101_legacy_scan',status='success',finished_at=timezone.now(),details=report))
    return report
