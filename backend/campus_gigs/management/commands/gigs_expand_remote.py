"""Automatically publish verified Nigeria-eligible remote jobs from permitted public APIs."""
from collections import Counter
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from campus_gigs.auto_rules import evaluate, category_slugs
from campus_gigs.discovery_open_feeds import collect_extended
from campus_gigs.models import JobSource, JobOpportunity, JobCandidate, CareerCategory, MaintenanceRun

PROVIDERS = {
    'Himalayas Remote Jobs API': ('https://himalayas.app', 'himalayas'),
    'Remotive Remote Jobs API': ('https://remotive.com', 'remotive'),
}

class Command(BaseCommand):
    help = 'Fetch and publish eligible Nigeria-accessible jobs from official Himalayas and Remotive APIs.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run',action='store_true')

    def handle(self,*args,**opts):
        if not opts.get('dry_run'):
            from django.core.management import call_command
            call_command('gigs_intelligence037',force=True,stdout=self.stdout)
            return
        response=collect_extended()
        candidates=response['candidates'];counts=Counter()
        excluded=response.get('excluded',[])
        self.stdout.write(f"Additional API jobs discovered: {len(candidates)}; source errors: {len(response['errors'])}")
        for err in response['errors']:
            self.stderr.write(f"Source error [{err['source']}]: {err['reason']}")
        # A source-level error must never delete jobs from successful sources.
        if opts['dry_run']:
            for job in candidates:
                decision,reason,_=evaluate(job,reuse_permitted=True)
                counts[(decision,reason)]+=1
            self.stdout.write(f"DRY RUN only; publication decisions: {dict(counts)}; foreign-only exclusions: {len(excluded)}")
            return
        now=timezone.now()
        # Only minimal factual metadata is persisted; full employer descriptions never saved.
        with transaction.atomic():
            sources={}
            for name,(url,provider) in PROVIDERS.items():
                db,_=JobSource.objects.get_or_create(name=name,defaults={
                    'base_url':url,'access_method':provider,'enabled':True,
                    'distribution_permitted':False,
                })
                sources[name]=db
            removed=0
            for item in excluded:
                db_source=sources.get(item['source'])
                if db_source:
                    removed += JobOpportunity.objects.filter(source=db_source,external_job_id=item['source_id'],active=True).update(active=False)
            for item in candidates:
                db_source=sources[item['source']]
                if not db_source.enabled:continue
                decision,reason,meta=evaluate(item,reuse_permitted=True)
                counts[(decision,reason)]+=1
                source_id=item['source_id']; original=item['application_url']
                if decision=='reject':
                    JobOpportunity.objects.filter(source=db_source,external_job_id=source_id).update(active=False)
                    continue
                if decision=='hold':
                    JobOpportunity.objects.filter(source=db_source,external_job_id=source_id).update(active=False)
                    continue
                compensation={'paid':'Paid — amount not necessarily disclosed','unpaid':'Unpaid',
                              'unconfirmed':'Payment not confirmed'}[meta['pay_status']]
                if item.get('paid_evidence') and meta['pay_status']=='unconfirmed':
                    compensation='Paid — amount not necessarily disclosed'
                defaults={
                    'title':item['title'][:240],'employer':item['employer'][:200],
                    'description':'','arrangement':'remote','state':'',
                    'compensation':compensation,
                    'nigeria_eligible':True,'paid_confirmed':(meta['pay_status']=='paid' or bool(item.get('paid_evidence'))),
                    'undergraduate_eligible':True,
                    'application_url':original[:1200],
                    'source_evidence':f"Via {item['attribution']} public API. Nigeria eligibility from the API's country restrictions; original listing is authoritative. Apply via the linked provider listing. No description copied.",
                    'last_verified':now,'published_at':now,'active':True,
                }
                obj,_=JobOpportunity.objects.update_or_create(source=db_source,external_job_id=source_id,defaults=defaults)
                tags=[]
                for slug in category_slugs(item['title']):
                    tag,_=CareerCategory.objects.get_or_create(slug=slug,defaults={'name':slug.replace('-',' ').title()})
                    tags.append(tag)
                obj.categories.set(tags)
                JobCandidate.objects.filter(source_name=item['source'],source_id=source_id).delete()
            for source_name,db in sources.items():
                short_name='Himalayas' if source_name.startswith('Himalayas') else 'Remotive'
                errors=[e['reason'] for e in response['errors'] if e['source']==short_name]
                if errors:
                    db.last_error='; '.join(errors)[:2000]
                    db.save(update_fields=['last_error'])
                else:
                    db.last_error='';db.last_success=now
                    db.save(update_fields=['last_error','last_success'])
            # Existing refresh command performs global cleanup. Maintain only a 60-day
            # expiry here; don't delete items for providers that temporarily fail.
            JobOpportunity.objects.filter(last_verified__lt=now-timedelta(days=60)).update(active=False)
            MaintenanceRun.objects.create(task='jobs_expand_remote',
                status='partial' if response['errors'] else 'success',finished_at=now,
                details={'discovered':len(candidates),'providers_checked':response['providers_checked'],
                         'decisions':{f'{k[0]}:{k[1]}':v for k,v in counts.items()},'excluded_foreign_only':len(excluded),'deactivated_foreign_only':removed,'errors':response['errors']})
        self.stdout.write(self.style.SUCCESS(f"EXTRA API PUBLICATION: {sum(v for k,v in counts.items() if k[0]=='eligible')} eligible; {sum(v for k,v in counts.items() if k[0]=='hold')} held; {sum(v for k,v in counts.items() if k[0]=='reject')} rejected"))
        self.stdout.write(f"DEACTIVATED FOREIGN-ONLY JOBS: {removed}; SOURCE EXCLUSIONS: {len(excluded)}")
        self.stdout.write(f"ACTIVE PUBLISHED TOTAL: {JobOpportunity.objects.filter(active=True).count()}")
