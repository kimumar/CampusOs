"""Explore recorded, explicitly approved employer pages using existing ATS extraction.
No arbitrary crawling, new provider subscription, or permission inheritance.
"""
from collections import Counter
from datetime import timedelta
from time import monotonic
from urllib.parse import urlsplit
from django.utils import timezone
from django.db.models import Q
from .models import SourceEvidence037,MaintenanceRun
from .source_registry035 import register_leads
from .strategy037 import extract_boards
from .safety036 import Transport
from .automation_control035 import settings_now
from .recruitment055j import distinct_pages
TASK='gigs055j_employer_expansion'

def expand(limit=12,seconds=90):
    if type(limit) is not int or not 1<=limit<=30 or type(seconds) is not int or not 1<=seconds<=180:raise ValueError('Invalid expansion budget')
    now=timezone.now();started=monotonic();stats=Counter(pages=0,requests=0,new_leads=0,known=0,errors=0)
    if settings_now()['paused']:return {'paused':True}
    # Recent attempts include errors; cooldown prevents hammering failed hosts.
    recent=list(MaintenanceRun.objects.filter(task=TASK,started_at__gte=now-timedelta(days=7)).values_list('details',flat=True).iterator(chunk_size=100))
    visited={d.get('page') for d in recent if d.get('page')};seen_ids={d.get('source_id') for d in recent if d.get('source_id')}
    q=SourceEvidence037.objects.filter(source__enabled=True,source__distribution_permitted=True,source__terms_checked_at__isnull=False,permission_expires__gt=now).exclude(official_employer_url='').exclude(permission_url='').exclude(permission_note='').exclude(source_id__in=seen_ids).filter(Q(last_probe__isnull=True)|Q(last_probe__lt=now-timedelta(hours=1))).order_by('last_probe','pk')
    rows=({'id':r['source_id'],'url':r['official_employer_url']} for r in q.values('source_id','official_employer_url').iterator(chunk_size=100) if r['official_employer_url'] not in visited)
    from accounts.worker_run056y import checkpoint,WorkerStop
    for sid,url in distinct_pages(rows,limit):
        checkpoint()
        if settings_now()['paused'] or monotonic()-started>=seconds:break
        # Recheck permission immediately before retrieval.
        e=q.select_related('source').filter(source_id=sid,official_employer_url=url,permission_expires__gt=timezone.now()).first()
        if not e:continue
        event=MaintenanceRun.objects.create(task=TASK,details={'source_id':sid,'page':url});t=Transport({urlsplit(url).hostname},budget=4,timeout=5,max_bytes=1_000_000)
        try:
            page=t.public_page(url,limit=1_000_000).decode('utf-8','replace')
            # Permission/URL/terms can change while network I/O is running.
            # No lead grants permission. Existing disabled/rejected sources remain unchanged.
            from .legacy_fence_r98 import fenced_atomic
            leads=extract_boards(page)[:100]
            with fenced_atomic():
                checkpoint()
                if settings_now()['paused'] or monotonic()-started>=seconds or not q.filter(pk=e.pk,source_id=sid,official_employer_url=url,permission_url=e.permission_url,permission_note=e.permission_note,permission_expires=e.permission_expires,permission_expires__gt=timezone.now(),source__terms_checked_at=e.source.terms_checked_at).exists():
                    raise ValueError('Employer discovery authority changed')
                result=register_leads(leads,False)
            stats['pages']+=1;stats['new_leads']+=result['new_leads'];stats['known']+=result['known'];event.status='success';event.details.update(new_leads=result['new_leads'],known=result['known'])
        except WorkerStop:
            event.status='interrupted';raise
        except Exception as exc:
            stats['errors']+=1;event.status='failed';event.details['error']=type(exc).__name__
        finally:
            stats['requests']+=t.requests;event.details['requests']=t.requests;event.finished_at=timezone.now();event.save(update_fields=['status','details','finished_at'])
    return dict(stats)
