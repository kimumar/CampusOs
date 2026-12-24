from django.core.management.base import BaseCommand
from accounts.worker_run056y import checkpoint
from cwic.supervision_m08 import observe
import json,time
from django.db import close_old_connections, OperationalError, InterfaceError
from cwic.worker_recovery_rules_r111 import loop_retry_seconds
class Command(BaseCommand):
    help='Independent bounded worker claim observer; never restarts or terminates processes.'
    def add_arguments(self,p):p.add_argument('--loop',action='store_true')
    def handle(self,*args,**options):
        failures=0
        while True:
            try:
                close_old_connections();checkpoint();self.stdout.write(json.dumps(observe()))
            except (OperationalError, InterfaceError) as exc:
                if not options['loop']:raise
                failures+=1;self.stderr.write('Observer database temporarily unavailable: '+type(exc).__name__)
                time.sleep(loop_retry_seconds(failures));continue
            failures=0
            if not options['loop']:return
            time.sleep(60)
