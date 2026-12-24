"""Import safely eligible jobs through Jobicy, storing minimal metadata only."""
from campus_gigs.legacy_fence_r98 import guarded_command, fenced_atomic
from collections import Counter
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from campus_gigs.models import JobSource, JobOpportunity, CareerCategory, JobCandidate, MaintenanceRun
from campus_gigs.auto_rules import evaluate, category_slugs
from campus_gigs.discovery_jobicy import collect

class Command(BaseCommand):
    help='Refresh Jobicy opportunities with a hard Nigeria and experience screening gate.'
    def add_arguments(self,parser):parser.add_argument('--dry-run',action='store_true')
    @guarded_command
    def handle(self,*args,**options):
        result=collect();counts=Counter()
        for item in result['candidates']:
            decision,reason,_=evaluate(item,reuse_permitted=True)
            counts[(decision,reason)]+=1
        self.stdout.write(f"Jobicy discovered: {len(result['candidates'])}; errors: {len(result['errors'])}; foreign-only excluded: {len(result['excluded'])}")
        if options['dry_run']:
            self.stdout.write(f'DRY RUN decisions: {dict(counts)}');return
        now=timezone.now()
        with fenced_atomic():
            source,_=JobSource.objects.get_or_create(name='Jobicy Remote Jobs API',defaults={
              'base_url':'https://jobicy.com','access_method':'jobicy','enabled':True,'distribution_permitted':False})
            if not source.enabled:
                self.stdout.write('Jobicy source disabled; no publication');return
            deactivated=0
            for item in result['excluded']:
                deactivated+=JobOpportunity.objects.filter(source=source,external_job_id=item['source_id'],active=True).update(active=False)
            for item in result['candidates']:
                decision,reason,meta=evaluate(item,reuse_permitted=True)
                if decision!='eligible':
                    deactivated+=JobOpportunity.objects.filter(source=source,external_job_id=item['source_id'],active=True).update(active=False)
                    continue
                pay_confirmed=meta['pay_status']=='paid' or bool(item.get('paid_evidence'))
                compensation=('Unpaid' if meta['pay_status']=='unpaid' else
                             'Paid — amount not necessarily disclosed' if pay_confirmed else
                             'Payment not confirmed')
                obj,_=JobOpportunity.objects.update_or_create(source=source,external_job_id=item['source_id'],defaults={
                  'title':item['title'],'employer':item['employer'],'description':'',
                  'arrangement':'remote','state':'','compensation':compensation,
                  'nigeria_eligible':True,'paid_confirmed':pay_confirmed,'undergraduate_eligible':True,
                  'application_url':item['application_url'][:1200],
                  'source_evidence':'Jobicy official API, country restriction screened against full job description. Check original listing for all requirements.',
                  'last_verified':now,'published_at':now,'active':True})
                tags=[]
                for slug in category_slugs(item['title']):
                    category,_=CareerCategory.objects.get_or_create(slug=slug,defaults={'name':slug.replace('-',' ').title()})
                    tags.append(category)
                obj.categories.set(tags)
                JobCandidate.objects.filter(source_name='Jobicy Remote Jobs API',source_id=item['source_id']).delete()
            if result['errors']:
                source.last_error='; '.join(result['errors'])[:2000]
                source.save(update_fields=['last_error'])
            else:
                source.last_success=now;source.last_error=''
                source.save(update_fields=['last_success','last_error'])
            MaintenanceRun.objects.create(task='jobs_expand_jobicy',status='partial' if result['errors'] else 'success',
              finished_at=now,details={'discovered':len(result['candidates']),'excluded':len(result['excluded']),
              'deactivated':deactivated,'decisions':{f'{k[0]}:{k[1]}':v for k,v in counts.items()},'errors':result['errors']})
        self.stdout.write(self.style.SUCCESS(f'Jobicy eligible: {sum(v for k,v in counts.items() if k[0]=="eligible")}; deactivated: {deactivated}; ACTIVE PUBLISHED: {JobOpportunity.objects.filter(active=True).count()}'))
