"""Recruitment-only retention, with bounded deletion, pre-deletion backups and audit.
No full rejected vacancy descriptions are retained by this engine. A short-lived
hash suppresses identical observations; changed evidence always re-enters screening.
"""
from .legacy_fence_r98 import fenced_atomic
from datetime import timedelta
from pathlib import Path
import hashlib,json,os,sqlite3,tempfile
from contextlib import closing
from collections import Counter
from django.db import connection,transaction
from django.conf import settings
from django.db.models import Q
from django.db.models.deletion import Collector
from django.utils import timezone
from .models import JobCandidate,JobOpportunity,MaintenanceRun
from .models036 import JobVerification036

TASK='gigs045_sanitation'
MARK='discarded045'
# Deliberately exclude uncertain statuses, temporary failures, and owner decisions.
DEFINITE=frozenset({'generic_registration','not_active_vacancy','geographic_exclusion','nigeria_excluded','upfront_fee','applicant_fee_or_payment_demand','unpaid','unpaid_nonremote','senior_title','experience_over_two_years','advanced_qualification_required','beginner_explicitly_excluded','non_nigerian_onsite_or_hybrid','expired_deadline','closed_application','provider_listing_unavailable','duplicate_verified'})
ALLOWED_MODELS={'campus_gigs.jobopportunity','campus_gigs.jobopportunity_categories','campus_gigs.jobverification036','campus_gigs.savedjob036','campus_gigs.jobcandidate'}

def observation_hash(row):
    from .semantics047 import VERSION
    fields=('source_id','title','employer','location','workplace_type','application_url','_screening_description','description','deadline','_beginner_label','_geography_excluded','_structured_experience_months','_structured_geography_unresolved')
    return hashlib.sha256(json.dumps([VERSION,*[row.get(k) for k in fields]],ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()

def discard_marker(reason,row):
    if reason not in DEFINITE:raise ValueError('Not a definitive discard')
    return reason+':'+observation_hash(row)

def compact_outcome(candidate,reason,row):
    if reason not in DEFINITE:return False
    # Owner decisions are never removed or silently replaced.
    return bool(JobCandidate.objects.filter(pk=candidate.pk).exclude(review_status='rejected').update(review_status=MARK,description=discard_marker(reason,row),employer='',title='',location='',application_url='',discovered_at=timezone.now()))

def same_discard(candidate,row,now):
    return bool(candidate and candidate.review_status==MARK and candidate.discovered_at>=now-timedelta(days=7) and candidate.description.split(':',1)[0] not in ('closed_application','provider_listing_unavailable','unpaid') and candidate.description.rsplit(':',1)[-1]==observation_hash(row))

def mark_removed(qs,reason):
    """Persist explicit closure/rejection evidence; never infer closure from absent page rows."""
    if reason not in DEFINITE:raise ValueError('Uncertain removal reason')
    ids=list(qs.values_list('pk',flat=True))
    for v in JobVerification036.objects.filter(job_id__in=ids):
        v.evidence={**v.evidence,'removal_reason045':reason,'removal_verified_at045':timezone.now().isoformat()}
        v.save(update_fields=['evidence'])
    return qs.update(active=False)

def backup_sqlite(now):
    """Online backup, validated before any automatic hard deletion. Never copy a live WAL file."""
    if connection.vendor!='sqlite':raise RuntimeError('Automatic hard deletion requires a configured database backup; PostgreSQL purge not enabled')
    path=Path(connection.settings_dict['NAME']).resolve()
    if not path.is_file():raise RuntimeError('Persistent SQLite database not found')
    root=Path(settings.BASE_DIR).resolve().parent
    folder=root.parent/(root.name+'.campuswalk_backups')/'sanitation045'/hashlib.sha256(str(path).encode()).hexdigest()[:12]
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/('recruitment_'+now.strftime('%Y%m%d_%H%M%S_%f')+'.sqlite3')
    if not dest.exists():
        from cwic.resource_limits_r98 import backup_room
        backup_room(path,folder)
        fd,temp=tempfile.mkstemp(prefix='backup_',suffix='.tmp',dir=folder);os.close(fd)
        try:
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=15)) as src, closing(sqlite3.connect(temp)) as dst:
                src.backup(dst)
                if dst.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise RuntimeError('Backup integrity failed')
                dst.commit()
            os.replace(temp,dest)
        finally:
            if os.path.exists(temp):os.unlink(temp)
    with closing(sqlite3.connect(dest.as_uri()+'?mode=ro',uri=True)) as db:
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok' or not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='campus_gigs_jobopportunity'").fetchone():raise RuntimeError('Backup verification failed')
    # Preserve existing verified recovery evidence; retention requires explicit review.
    return dest

def safe_delete(qs):
    """Validate all cascades before deleting; never touch accounts or other apps."""
    c=Collector(using=qs.db);c.collect(qs)
    labels={model._meta.label_lower for model in c.data}
    labels.update(query.model._meta.label_lower for query in c.fast_deletes)
    if labels-ALLOWED_MODELS or c.field_updates:raise RuntimeError('Unexpected recruitment delete cascade')
    _,by_model=c.delete();return by_model.get(qs.model._meta.label,0)

def run(limit=1000, dry_run=False, backup=backup_sqlite):
    now=timezone.now();stats=Counter();limit=max(1,min(2000,int(limit)))
    # All conclusively closed jobs are hidden before physical removal by the ordinary feed.
    expired=JobOpportunity.objects.filter(deadline__lt=now).exclude(reported_closed=True).filter(tracked_applications055k__isnull=True)
    confirmed=JobOpportunity.objects.filter(active=False,verification036__evidence__removal_reason045__in=list(DEFINITE)).exclude(reported_closed=True).filter(tracked_applications055k__isnull=True)
    stale=JobOpportunity.objects.filter(active=False,reported_closed=False,tracked_applications055k__isnull=True,last_verified__lt=now-timedelta(days=30),verification036__observed_at__lt=now-timedelta(days=30))
    # Stale is a retention decision, not a confirmed closure. Fresh rows cannot match.
    jobs=JobOpportunity.objects.filter(Q(pk__in=expired.values('pk'))|Q(pk__in=confirmed.values('pk'))|Q(pk__in=stale.values('pk'))).filter(student_reports055j__isnull=True,tracked_applications055k__isnull=True)
    job_ids=list(jobs.order_by('pk').values_list('pk',flat=True)[:limit]);stats['jobs_due']=len(job_ids)
    # Delete candidate payloads only after processing or expiry; keep unassessed legacy records
    # for recovery. Owner-rejected records retain their block, but are compacted separately.
    candidates=JobCandidate.objects.filter(Q(review_status=MARK,discovered_at__lt=now-timedelta(days=7))|Q(review_status='published')|Q(review_status='search_lead',discovered_at__lt=now-timedelta(days=14)))
    # Unresolved evidence is not a confirmed invalid vacancy. Do not delete holds solely by age.
    candidates=candidates.exclude(review_status=MARK,description__startswith='unpaid:',discovered_at__gte=now-timedelta(days=30)).exclude(review_status__in=['pending','auto_excluded'],description__startswith='unpaid;',discovered_at__gte=now-timedelta(days=30))
    candidate_ids=list(candidates.order_by('pk').values_list('pk',flat=True)[:limit]);stats['candidates_due']=len(candidate_ids)
    stats['compact_fingerprints']=JobCandidate.objects.filter(review_status=MARK).count()
    if dry_run:return dict(stats)
    with fenced_atomic():
        event=MaintenanceRun.objects.create(task=TASK,details={'stage':'backup','counters':dict(stats)})
    try:
        if connection.vendor=='postgresql' and (job_ids or candidate_ids):
            # Soft-hide verified expired rows; do not hard-delete without a restore-proven retention process.
            with fenced_atomic():
                stats['expired_hidden']=expired.filter(active=True,pk__in=job_ids).update(active=False)
            stats['hard_delete_deferred_postgres']=len(job_ids)+len(candidate_ids)
        elif job_ids or candidate_ids:
            backup(now)
            with fenced_atomic():
                # Recheck the original predicate at write time. The worker lock prevents overlapping writers.
                stats['jobs_deleted']=safe_delete(jobs.filter(pk__in=job_ids))
                stats['candidates_deleted']=safe_delete(candidates.filter(pk__in=candidate_ids))
        event.status='success'
    except Exception as exc:
        event.status='failed';stats['jobs_deleted']=0;stats['candidates_deleted']=0;stats['errors']+=1;event.details['error']=type(exc).__name__
    finally:
        with fenced_atomic():
            event.details={**event.details,'stage':'completed','counters':dict(stats)};event.finished_at=timezone.now();event.save(update_fields=['details','status','finished_at'])
    return dict(stats)
