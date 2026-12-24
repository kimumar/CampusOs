"""Fetch reviewed Ashby boards to a private candidate report; NEVER publish automatically."""
import json
from pathlib import Path
from django.core.management.base import BaseCommand,CommandError
from campus_gigs.discovery.ashby_approved034 import collect_approved

class Command(BaseCommand):
    help='Read approved Ashby employer boards and export review candidates; does not publish or modify database.'
    def add_arguments(self,parser):
        parser.add_argument('--config',required=True,help='JSON config containing explicitly approved Ashby boards')
        parser.add_argument('--out',required=True,help='New path for private JSON review output')
    def handle(self,*args,**options):
        config_path=Path(options['config']).expanduser().resolve()
        output_path=Path(options['out']).expanduser().resolve()
        if output_path.exists():raise CommandError('Output exists; refusing overwrite')
        try:config=json.loads(config_path.read_text(encoding='utf-8'))
        except (OSError,ValueError) as exc:raise CommandError('Configuration unavailable or invalid') from exc
        result=collect_approved(config)
        output_path.parent.mkdir(parents=True,exist_ok=True)
        output_path.write_text(json.dumps(result,indent=2),encoding='utf-8')
        self.stdout.write(f"Ashby boards checked={result['boards_checked']}; review-only candidates={len(result['candidates'])}; errors={len(result['errors'])}; nothing published")
