from cwic.worker_lock_m07 import guarded_cycle_command
import json
from django.core.management.base import BaseCommand, CommandError
from accounts.checkout_reconcile_m01 import reconcile_pending

class Command(BaseCommand):
    help='Reconcile pending Paystack or OPay quotes; never initiates payments. Requires explicit --apply.'
    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true')
        parser.add_argument('--limit', type=int, default=20)
        parser.add_argument('--provider', choices=('paystack','opay','both'), default='paystack')
    @guarded_cycle_command
    def handle(self, *args, **options):
        if not options['apply']:
            raise CommandError('Explicit --apply required; no provider calls made')
        try:
            if options['provider']=='paystack':
                report=reconcile_pending(options['limit'])
            else:
                from accounts.checkout_batch_m51a import reconcile_checkouts
                report=reconcile_checkouts(limit=options['limit'],paystack=options['provider']=='both',opay=True)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(report, sort_keys=True))
