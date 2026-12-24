"""Owner-approved public university feed intake. Review before publication."""
import hashlib
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from .models import InstitutionalNoticeSource,InstitutionalNoticeCandidate,Announcement
from .notice_rules055c import institutional_category
from .discovery053 import fetch_feed
from .source_cache_rules056 import scope_key
from .source_fetch051 import validate_url
from .services import record_event

def discover_notices(limit=3):
    if type(limit) is not int or not 1<=limit<=5:raise ValueError('Invalid source batch')
    now=timezone.now();result={'processed':0,'new':0,'changed':0,'failed':0}
    for source in InstitutionalNoticeSource.objects.filter(approved=True,next_due__lte=now).order_by('next_due','pk')[:limit]:
        lease=timezone.now()+timedelta(minutes=10)
        if InstitutionalNoticeSource.objects.filter(pk=source.pk,approved=True,next_due=source.next_due).update(next_due=lease)!=1:continue
        result['processed']+=1
        try:
            source.full_clean();rows=fetch_feed(source.feed_url,set(source.allowed_hosts),classify=institutional_category,scope=scope_key('institution',str(source.pk),[source.university_id,source.feed_url,sorted(source.allowed_hosts),source.permission_note]))
            with transaction.atomic():
                current=InstitutionalNoticeSource.objects.select_for_update().filter(pk=source.pk,approved=True,next_due=lease,feed_url=source.feed_url,university_id=source.university_id).first()
                if not current or current.allowed_hosts!=source.allowed_hosts or current.permission_note!=source.permission_note:continue
                for row in rows:
                    title=row['title'];body=row['evidence'];url=row['source_url']
                    if len(title)>160:continue
                    digest=hashlib.sha256((title+'\n'+body).encode()).hexdigest()
                    obj,new=InstitutionalNoticeCandidate.objects.get_or_create(source=current,source_url=url,defaults={'title':title,'body':body,'content_sha256':digest,'fetched_at':now})
                    if new:result['new']+=1
                    elif obj.content_sha256!=digest:
                        obj.title=title;obj.body=body;obj.content_sha256=digest;obj.fetched_at=now;obj.status='review';obj.save(update_fields=['title','body','content_sha256','fetched_at','status']);result['changed']+=1
                    else:InstitutionalNoticeCandidate.objects.filter(pk=obj.pk).update(fetched_at=now)
                current.last_success=timezone.now();current.next_due=current.last_success+timedelta(hours=current.refresh_hours);current.failures=0;current.last_error='';current.save(update_fields=['last_success','next_due','failures','last_error'])
        except Exception as exc:
            failures=min(source.failures+1,30);InstitutionalNoticeSource.objects.filter(pk=source.pk,next_due=lease).update(next_due=timezone.now()+timedelta(hours=min(168,2**min(failures,7))),failures=failures,last_error=type(exc).__name__[:100]);result['failed']+=1
    return result

@transaction.atomic
def publish_reviewed(actor,pk,digest):
    """Legacy university-wide publication retired; preserve existing reviewed records."""
    raise PermissionError('University-wide announcement publication is retired; use authorized class communication.')
