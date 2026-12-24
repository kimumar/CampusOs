"""Compatibility entrypoint; use the same writer lock, progress and audit as all workers."""
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

class Command(BaseCommand):
    help='Persistent autonomous recruitment intelligence tick (run on backend host).'
    def add_arguments(self,p):
        p.add_argument('--scheduled',action='store_true')
        p.add_argument('--limit',type=int,help='Legacy argument, use Owner settings to configure batch')
        p.add_argument('--audit',action='store_true')
        p.add_argument('--force',action='store_true')
        p.add_argument('--request-budget',type=int,default=50)
    def handle(self,*args,**opts):
        if not 1<=opts['request_budget']<=100:raise CommandError('Budget must be 1–100 per transport')
        call_command('gigs_autonomous042',audit=opts['audit'],force=opts['force'],request_budget=opts['request_budget'],stdout=self.stdout,stderr=self.stderr)
