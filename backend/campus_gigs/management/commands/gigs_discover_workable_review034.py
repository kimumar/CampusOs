"""Export Workable official vacancy candidates. Deliberately does not publish."""
import json
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from campus_gigs.discovery.workable_approved034 import collect_approved

class Command(BaseCommand):
    help='Collect approved public Workable boards as private review candidates'
    def add_arguments(self,parser):
        parser.add_argument('--config',required=True)
        parser.add_argument('--out',required=True)
    def handle(self,*args,**kw):
        try:
            config=json.loads(Path(kw['config']).expanduser().read_text(encoding='utf-8'))
            out=collect_approved(config)
        except (OSError,ValueError,TypeError) as exc:raise CommandError('Missing or invalid configuration') from exc
        output=Path(kw['out']).expanduser().resolve()
        if output.exists():raise CommandError('Refusing to overwrite existing review report')
        output.parent.mkdir(parents=True,exist_ok=True)
        output.write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8')
        self.stdout.write('Workable employers=%s candidates=%s errors=%s published=0' % (out['boards_checked'],len(out['candidates']),len(out['errors'])))
