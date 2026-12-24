"""Manually import permitted listings from official AI-work vacancy pages for review."""
from campus_gigs.legacy_fence_r98 import guarded_command, fenced_atomic
import json
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from campus_gigs.ai_review_import034 import queue_items
class Command(BaseCommand):
    help='Import documented individual AI vacancies into unpublished review queue; dry-run by default.'
    def add_arguments(self,parser):
        parser.add_argument('--input',required=True,help='Local JSON array of verified official individual vacancy records')
        parser.add_argument('--commit',action='store_true',help='Queue for manual review; never auto-publish')
    @guarded_command
    def handle(self,*args,**options):
        try:
            path=Path(options['input']).resolve()
            if not path.is_file() or path.stat().st_size>1024*1024:raise ValueError('Input missing or exceeds 1MB')
            records=json.loads(path.read_text(encoding='utf8'))
            if not isinstance(records,list) or len(records)>300:raise ValueError('Expected an array of <=300 vacancy records')
            count,queued=queue_items(records,dry_run=not options['commit'])
        except (ValueError,OSError,TypeError) as exc:raise CommandError(str(exc)) from exc
        self.stdout.write(f'Validated {count}; queued for manual verification: {queued}; published: 0')
