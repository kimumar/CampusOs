from cwic.worker_lock_m07 import guarded_cycle_command
import json
from django.core.management.base import BaseCommand,CommandError
from accounts.rtdn_queue_m01 import process

class Command(BaseCommand):
    help='Reconcile known sandbox Google notifications; no live payments or access.'
    def add_arguments(self,parser):
        parser.add_argument('--apply',action='store_true');parser.add_argument('--limit',type=int,default=10)
    @guarded_cycle_command
    def handle(self,*args,**opts):
        if not opts['apply']:raise CommandError('Explicit --apply required')
        try:result=process(opts['limit'])
        except ValueError as exc:raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(result,sort_keys=True))
