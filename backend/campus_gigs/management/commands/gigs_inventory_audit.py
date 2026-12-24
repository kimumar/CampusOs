from campus_gigs.legacy_fence_r98 import guarded_command
"""Inventory hygiene without destructive effects from flaky upstream feeds."""
from collections import Counter
from datetime import timedelta
from urllib.parse import urlsplit, urlunsplit
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from campus_gigs.models import JobOpportunity, JobCandidate, JobSource, MaintenanceRun

TRACKING=('utm_', 'fbclid', 'gclid')
def canonical(url):
    try:
        parsed=urlsplit(url)
        if parsed.scheme!='https' or not parsed.netloc:return ''
        # Drop marketing query parameters only; preserve job ID queries to prevent conflation.
        query='&'.join(q for q in parsed.query.split('&') if q and not q.lower().startswith(TRACKING))
        return urlunsplit(('https',parsed.netloc.casefold(),parsed.path.rstrip('/'),query,''))
    except ValueError:return ''

class Command(BaseCommand):
    help='Expire confirmed deadlines, deduplicate exact links and report source quality.'
    def add_arguments(self,parser):parser.add_argument('--dry-run',action='store_true')
    def handle(self,*args,**options):
        if options.get('dry_run'):return self._run(*args,**options)
        return self._guarded(*args,**options)
    @guarded_command
    def _guarded(self,*args,**options):return self._run(*args,**options)
    def _run(self,*args,**options):
        now=timezone.now();counts=Counter();seen={};duplicates=[]
        for job in JobOpportunity.objects.filter(active=True).select_related('source').order_by('-last_verified','-pk').iterator():
            if job.deadline and job.deadline < now:
                counts['expired_deadline']+=1;duplicates.append(job.pk);continue
            # Do not consider a timeout or absent feed evidence proof that a job closed.
            key=canonical(job.application_url)
            if key and key in seen:
                counts['duplicate_application_link']+=1;duplicates.append(job.pk)
            elif key:seen[key]=job.pk
        sources=[]
        for src in JobSource.objects.all().order_by('name'):
            sources.append({'name':src.name,'enabled':src.enabled,
                'active':JobOpportunity.objects.filter(source=src,active=True).count(),
                'last_success':src.last_success.isoformat() if src.last_success else None,
                'error':bool(src.last_error)})
        if not options['dry_run']:
            with transaction.atomic():
                if duplicates:JobOpportunity.objects.filter(pk__in=duplicates).update(active=False)
                # Remove obsolete unpublished drafts after 21 days, not current listings.
                counts['old_candidates_deleted']=JobCandidate.objects.filter(discovered_at__lt=now-timedelta(days=21)).delete()[0]
                MaintenanceRun.objects.create(task='jobs_inventory_audit',status='success',finished_at=now,
                    details={'removed':dict(counts),'active_after':JobOpportunity.objects.filter(active=True).count(),
                             'sources':sources[:80], 'note':'No jobs removed solely for source timeout'})
        self.stdout.write(f'INVENTORY AUDIT: {dict(counts)}; source_count={len(sources)}; active={JobOpportunity.objects.filter(active=True).count()}; dry_run={options["dry_run"]}')
        for s in sources:
            self.stdout.write(f'SOURCE {s["name"]}: active={s["active"]} error={s["error"]} enabled={s["enabled"]}')
