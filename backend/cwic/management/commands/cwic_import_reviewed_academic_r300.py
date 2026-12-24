"""Explicit local operator import. Network path requires separate explicit deployment approval; never approves source material."""
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from cwic.academic_knowledge_r300 import SOURCE_LIMIT
from cwic.academic_knowledge_store_r300 import import_reviewed,fetch_reviewed

class Command(BaseCommand):
    help='Import exact independently reviewed local public academic bytes into an approved slot.'
    def add_arguments(self,parser):
        parser.add_argument('slot',type=int); parser.add_argument('file',type=Path,nargs='?'); parser.add_argument('--fetch',action='store_true')
    def handle(self,*args,**options):
        try:
            if options['fetch']:
                if options['file'] is not None:raise ValueError('choose local file or fetch')
                result=fetch_reviewed(options['slot'])
            else:
                if options['file'] is None:raise ValueError('local file required')
                with options['file'].open('rb') as f: raw=f.read(SOURCE_LIMIT+1)
                if len(raw)>SOURCE_LIMIT:raise ValueError('source file too large')
                result=import_reviewed(options['slot'],raw)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,RecursionError) as exc:
            raise CommandError('Reviewed import rejected') from exc
        self.stdout.write(str(result))
