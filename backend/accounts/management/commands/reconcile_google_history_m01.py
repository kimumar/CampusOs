from cwic.worker_lock_m07 import guarded_cycle_command
import json
from django.core.management.base import BaseCommand,CommandError
from accounts.google_history_m01 import reconcile_known,scan_voids,recover_order
from accounts.google_billing_m01 import GoogleUnavailable
class Command(BaseCommand):
    help='Refresh known Google orders or scan recent voids. Never initiates a charge/refund.'
    def add_arguments(self,p):
        p.add_argument('--apply',action='store_true');p.add_argument('--voids',action='store_true');p.add_argument('--purchase-id',type=int);p.add_argument('--order-id');p.add_argument('--limit',type=int,default=10)
    @guarded_cycle_command
    def handle(self,*args,**opts):
        if not opts['apply']:raise CommandError('Explicit --apply required')
        if bool(opts['purchase_id'])!=bool(opts['order_id']) or (opts['voids'] and opts['purchase_id']):raise CommandError('Choose one reconciliation mode')
        try:
            result=({'state':recover_order(opts['purchase_id'],opts['order_id'])} if opts['purchase_id'] else scan_voids(opts['limit']) if opts['voids'] else reconcile_known(opts['limit']))
        except (ValueError,GoogleUnavailable):raise CommandError('Provider history unresolved; no payment action taken') from None
        self.stdout.write(json.dumps(result,sort_keys=True))
