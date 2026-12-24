"""Read-only Campus Gigs growth report to measure the real 1,000-job shortfall."""
import json
from collections import Counter
from pathlib import Path
from django.core.management.base import BaseCommand
from django.utils import timezone
from campus_gigs.models import JobOpportunity, JobCandidate, JobSource
from campus_gigs.source_growth034 import summarize

class Command(BaseCommand):
    help='Report real published jobs, review queue, source coverage, and target shortfall; never modifies records.'
    def add_arguments(self, parser):
        parser.add_argument('--target',type=int,default=1000)
        parser.add_argument('--json-out',type=str,default='')
    def handle(self,*args,**options):
        target=options['target']
        if not 1<=target<=10000:raise ValueError('Target must be 1..10000')
        job_rows=list(JobOpportunity.objects.filter(active=True).select_related('source').values(
            'title','external_job_id','application_url','source_id'))
        for row in job_rows:row['source']=row.pop('source_id')
        summary=summarize(job_rows,target)
        source_rows=list(JobSource.objects.all().values('name','enabled','last_success','last_error'))
        summary['sources_configured_in_database']=len(source_rows)
        summary['sources_enabled_in_database']=sum(bool(s['enabled']) for s in source_rows)
        summary['sources_reporting_errors']=[s['name'] for s in source_rows if s['last_error']]
        summary['review_candidates_pending']=JobCandidate.objects.filter(review_status='pending').count()
        summary['generated_at']=timezone.now().isoformat()
        self.stdout.write(f"ACTIVE PUBLISHED={summary['active']} / {target}; SHORTFALL={summary['shortfall']}; PENDING REVIEW={summary['review_candidates_pending']}")
        for key,needed in summary['bucket_targets'].items():
            current=summary['estimated_bucket_counts'].get(key,0)
            self.stdout.write(f'  {key}: {current} active; planning target {needed}; gap {max(0,needed-current)}')
        self.stdout.write(f"SOURCE HEALTH: {summary['sources_enabled_in_database']} enabled, {len(summary['sources_reporting_errors'])} with errors")
        if options['json_out']:
            path=Path(options['json_out']).expanduser().resolve()
            if path.exists():raise ValueError('Report path already exists; refusing overwrite')
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(summary,indent=2,default=str),encoding='utf-8')
            self.stdout.write('Report saved: '+str(path))
