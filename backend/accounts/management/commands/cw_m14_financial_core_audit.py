from django.core.management.base import BaseCommand,CommandError
from accounts.financial_core_m14 import audit_withdrawal_invariants
class Command(BaseCommand):
    help='Read-only reconciliation of all M14 reward liabilities and withdrawal allocations.'
    def add_arguments(self,parser):parser.add_argument('--apply',action='store_true');parser.add_argument('--limit',type=int,default=10000)
    def handle(self,*args,**opts):
        if not opts['apply']:raise CommandError('Pass --apply to run the read-only bounded audit.')
        result=audit_withdrawal_invariants(limit=opts['limit']);self.stdout.write(str(result))
        if not result['passed']:raise CommandError('Financial ledger invariant review required.')
