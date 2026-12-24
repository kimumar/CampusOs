from cwic.worker_lock_m07 import guarded_cycle_command
from django.core.management.base import BaseCommand,CommandError
from accounts.policy_runtime_m09 import sync_pending,audit_effective
class Command(BaseCommand):
    help='Acknowledge effective immutable M09 business policy revisions across all consumers.'
    def add_arguments(self,parser):parser.add_argument('--apply',action='store_true');parser.add_argument('--limit',type=int,default=100)
    @guarded_cycle_command
    def handle(self,*args,**opts):
        if not opts['apply']:raise CommandError('Pass --apply to run the bounded synchronization acknowledgement.')
        from accounts.scheduled_policy_m09_r31 import apply_due
        self.stdout.write(str({'activation':apply_due(),'sync':sync_pending(limit=opts['limit']),'verification':audit_effective()}))
