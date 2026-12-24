from cwic.worker_lock_m07 import guarded_cycle_command
from django.core.management.base import BaseCommand,CommandError
from accounts.provider_history_discovery_m13 import scan_active
class Command(BaseCommand):
    help='Read-only, bounded Paystack recurring invoice history discovery; exact matches enter the existing verifier queue.'
    def add_arguments(self,parser):parser.add_argument('--apply',action='store_true');parser.add_argument('--limit',type=int,default=20);parser.add_argument('--pages',type=int,default=2)
    @guarded_cycle_command
    def handle(self,*args,**opts):
        if not opts['apply']:raise CommandError('Pass --apply to run the bounded provider history scan.')
        self.stdout.write(str(scan_active(limit=opts['limit'],pages_per_run=opts['pages'])))
