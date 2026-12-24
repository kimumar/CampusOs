from campus_gigs.legacy_fence_r98 import guarded_command, fenced_atomic
import json
from pathlib import Path
from django.core.management.base import BaseCommand
from campus_gigs.source_registry035 import register_leads,import_bundled
class Command(BaseCommand):
    help='Import official board discovery leads as disabled until terms and employer identity are reviewed.'
    def add_arguments(self,p):
        p.add_argument('--file',default=str(Path(__file__).resolve().parents[2]/'discovery'/'sources.json'))
        p.add_argument('--apply',action='store_true')
        p.add_argument('--import-bundled',action='store_true')
    @guarded_command
    def handle(self,*args,**options):
        if options['import_bundled']:
            self.stdout.write(json.dumps(import_bundled()));return
        raw=json.loads(Path(options['file']).read_text(encoding='utf-8'))
        self.stdout.write(json.dumps(register_leads(raw['sources'],not options['apply'])))
