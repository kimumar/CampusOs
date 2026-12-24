"""Import approved-source ATS reports into the existing private JobCandidate queue.

Never publishes roles. Dry-run by default; source errors abort --apply.
"""
from campus_gigs.legacy_fence_r98 import guarded_command, fenced_atomic
import json
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from campus_gigs.models import JobCandidate
from campus_gigs.ats_review_queue034 import extract_review_candidates

class Command(BaseCommand):
    help = 'Review report -> private pending JobCandidate queue; never auto-publishes'
    def add_arguments(self,parser):
        parser.add_argument('--input',required=True,help='Review JSON from approved Ashby/Workable/SmartRecruiters adapter')
        parser.add_argument('--apply',action='store_true',help='Explicitly write pending records')
    @guarded_command
    def handle(self,*args,**kwargs):
        try:
            path=Path(kwargs['input']).expanduser()
            if path.stat().st_size>12_000_000:raise ValueError('Review report exceeds safe size')
            report=json.loads(path.read_text(encoding='utf-8'))
            rows,errors=extract_review_candidates(report)
        except (OSError,ValueError,TypeError) as e:raise CommandError('Invalid or unreadable review report') from e
        if errors:
            raise CommandError('Unsafe/malformed review entries: %s. No changes made.'%len(errors))
        if not kwargs['apply']:
            self.stdout.write('DRY RUN: %s safe pending candidates. Nothing published or saved.'%len(rows))
            return
        with fenced_atomic():
            for row in rows:
                JobCandidate.objects.update_or_create(
                    source_name=row['source_name'],source_id=row['source_id'],
                    defaults={**{k:v for k,v in row.items() if k not in ('source_name','source_id')},
                              'review_status':'pending'})
        self.stdout.write('Queued %s candidates for private review. Published=0.'%len(rows))
