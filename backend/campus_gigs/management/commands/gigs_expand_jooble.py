"""Opt-in Jooble API ingestion: source metadata only, never student applications."""
from campus_gigs.legacy_fence_r98 import guarded_command, fenced_atomic
from collections import Counter
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from campus_gigs.models import JobSource, JobOpportunity, CareerCategory, MaintenanceRun
from campus_gigs.auto_rules import evaluate
from campus_gigs.discovery_jooble import collect

SOURCE='Jooble licensed jobs API'
class Command(BaseCommand):
    help='Add Jooble jobs only with an authorized API key and proven eligibility.'
    def add_arguments(self,parser):parser.add_argument('--dry-run',action='store_true')
    @guarded_command
    def handle(self,*args,**options):
        result=collect()
        if result.get('skipped'):
            self.stdout.write(f'JOOBLE SKIPPED: {result["skipped"]}. Existing jobs retained.');return
        decisions=Counter();approved=[];excluded=[]
        for item in result['candidates']:
            decision,reason,meta=evaluate(item,reuse_permitted=True)
            decisions[reason]+=1
            if decision=='eligible': approved.append((item,meta))
            elif decision=='reject':excluded.append(item)
        self.stdout.write(f'JOOBLE: {len(result["candidates"])} candidates, eligible={len(approved)}, held={len(result["candidates"])-len(approved)-len(excluded)}, rejected={len(excluded)}, errors={len(result["errors"])}')
        if options['dry_run']:return
        now=timezone.now()
        with fenced_atomic():
            source,_=JobSource.objects.get_or_create(name=SOURCE,defaults={'base_url':'https://jooble.org','access_method':'licensed_api','enabled':True,'distribution_permitted':False})
            if not source.enabled:return
            for item in excluded:
                JobOpportunity.objects.filter(source=source,external_job_id=item['source_id'],active=True).update(active=False)
            for item,meta in approved:
                pay='Unpaid' if meta['pay_status']=='unpaid' else 'Paid — amount not necessarily disclosed' if meta['pay_status']=='paid' or item.get('paid_evidence') else 'Payment not confirmed'
                job,_=JobOpportunity.objects.update_or_create(source=source,external_job_id=item['source_id'],defaults={
                   'title':item['title'],'employer':item['employer'],'description':'',
                   'arrangement':meta['arrangement'],'state':meta['state'],'compensation':pay,
                   'nigeria_eligible':True,'paid_confirmed':pay.startswith('Paid'),
                   'undergraduate_eligible':True,'application_url':item['application_url'],
                   'source_evidence':'Jooble licensed API factual metadata; original listing controls eligibility; no description copied.',
                   'last_verified':now,'published_at':now,'active':True})
                tags=[]
                for slug in meta['categories']:
                    tag,_=CareerCategory.objects.get_or_create(slug=slug,defaults={'name':slug.replace('-',' ').title()})
                    tags.append(tag)
                job.categories.set(tags)
            source.last_error='; '.join(result['errors'])[:2000]
            if not result['errors']:source.last_success=now
            source.save(update_fields=['last_error','last_success'])
            MaintenanceRun.objects.create(task='jobs_expand_jooble',status='partial' if result['errors'] else 'success',finished_at=now,
                details={'candidates':len(result['candidates']),'published':len(approved),'errors':result['errors'][:10],'reasons':dict(decisions)})
