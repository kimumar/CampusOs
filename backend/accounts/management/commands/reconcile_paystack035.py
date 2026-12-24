from cwic.worker_lock_m07 import guarded_cycle_command
from django.core.management.base import BaseCommand,CommandError
from accounts.paystack_reconcile035 import audit
class Command(BaseCommand):
    help='Read-only Paystack receipt and settlement audit. No payouts or entitlement changes.'
    def add_arguments(self,p):p.add_argument('--limit',type=int,default=50)
    @guarded_cycle_command
    def handle(self,*args,**opts):
        try:run=audit(opts['limit'])
        except ValueError as exc:raise CommandError(str(exc))
        if run.status!='success':raise CommandError('Audit incomplete; owner review required')
        self.stdout.write('Audit records: '+str(len(run.details['records'])))
