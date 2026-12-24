"""Publish permitted Remote OK factual link metadata after strict screening."""
from campus_gigs.legacy_fence_r98 import guarded_command, fenced_atomic
from collections import Counter
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from campus_gigs.models import JobSource, JobOpportunity, CareerCategory, MaintenanceRun
from campus_gigs.auto_rules import evaluate, category_slugs
from campus_gigs.discovery_remoteok import collect

SOURCE='Remote OK public jobs API'
class Command(BaseCommand):
    help='Import Nigeria-eligible Remote OK vacancies, link to original postings.'
    def add_arguments(self, parser):parser.add_argument('--dry-run',action='store_true')
    @guarded_command
    def handle(self,*args,**opts):
        result=collect()
        counts=Counter()
        for item in result['candidates']:
            decision,reason,_=evaluate(item,reuse_permitted=True)
            counts[(decision,reason)]+=1
        if opts['dry_run']:
            self.stdout.write(f'REMOTE OK DRY RUN: {len(result["candidates"])} candidates, decisions={dict(counts)}, errors={result["errors"]}')
            return
        now=timezone.now()
        with fenced_atomic():
            source,_=JobSource.objects.get_or_create(name=SOURCE,defaults={'base_url':'https://remoteok.com', 'access_method':'remoteok', 'enabled':True,'distribution_permitted':False})
            if not source.enabled:
                self.stdout.write('Remote OK source disabled; skipping');return
            for entry in result['excluded']:
                JobOpportunity.objects.filter(source=source,external_job_id=entry['source_id'],active=True).update(active=False)
            for item in result['candidates']:
                decision,reason,meta=evaluate(item,reuse_permitted=True)
                if decision!='eligible':
                    JobOpportunity.objects.filter(source=source,external_job_id=item['source_id'],active=True).update(active=False)
                    continue
                confirmed=(meta['pay_status']=='paid' or bool(item.get('paid_evidence')))
                pay='Unpaid' if meta['pay_status']=='unpaid' else 'Paid — amount not necessarily disclosed' if confirmed else 'Payment not confirmed'
                obj,_=JobOpportunity.objects.update_or_create(source=source,external_job_id=item['source_id'],defaults={
                    'title':item['title'],'employer':item['employer'],'description':'','arrangement':'remote','state':'',
                    'compensation':pay,'nigeria_eligible':True,'paid_confirmed':confirmed,'undergraduate_eligible':True,
                    'application_url':item['application_url'][:1200],
                    'source_evidence':'Remote OK public API; source attribution and original Remote OK application link; candidate region and description checked. Verify live requirements on source.',
                    'last_verified':now,'published_at':now,'active':True})
                tags=[]
                for slug in category_slugs(item['title']):
                    tag,_=CareerCategory.objects.get_or_create(slug=slug,defaults={'name':slug.replace('-',' ').title()})
                    tags.append(tag)
                obj.categories.set(tags)
            if result['errors']:
                source.last_error='; '.join(result['errors'])[:2000]
                source.save(update_fields=['last_error'])
            else:
                source.last_success=now; source.last_error=''
                source.save(update_fields=['last_success','last_error'])
            MaintenanceRun.objects.create(task='jobs_expand_remoteok',status='partial' if result['errors'] else 'success',finished_at=now,
                details={'candidates':len(result['candidates']),'decisions':{f'{a}:{b}':n for (a,b),n in counts.items()},'errors':result['errors']})
        self.stdout.write(f'REMOTE OK: {len(result["candidates"])} candidates, {sum(n for (a,_),n in counts.items() if a=="eligible")} eligible, {len(result["errors"])} errors. ACTIVE: {JobOpportunity.objects.filter(active=True).count()}')
