from cwic.worker_lock_m07 import guarded_cycle_command
from django.core.management.base import BaseCommand,CommandError
from accounts.promotions_m15 import reconcile_refunds,release_retryable_reservations
class Command(BaseCommand):
    help='Reconcile settled promotion refunds and release only provider-confirmed failed checkout reservations.'
    def add_arguments(self,parser):parser.add_argument('--apply',action='store_true');parser.add_argument('--limit',type=int,default=100)
    @guarded_cycle_command
    def handle(self,*args,**opts):
        if not opts['apply']:raise CommandError('Pass --apply to run the bounded reconciliation.')
        self.stdout.write(str({'refunds':reconcile_refunds(opts['limit']),'failed_checkouts':release_retryable_reservations(opts['limit']),'money_moved':False}))
