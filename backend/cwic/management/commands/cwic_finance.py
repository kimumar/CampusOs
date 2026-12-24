from cwic.worker_lock_m07 import guarded_cycle_command
import json
from django.core.management.base import BaseCommand
from cwic.finance051 import reconcile
class Command(BaseCommand):
    help='Record source-backed journals and catch up recognized revenue. Does not move money.'
    def add_arguments(self,parser):parser.add_argument('--limit',type=int,default=500)
    @guarded_cycle_command
    def handle(self,*args,**options):self.stdout.write(json.dumps(reconcile(limit=options['limit']),sort_keys=True))
