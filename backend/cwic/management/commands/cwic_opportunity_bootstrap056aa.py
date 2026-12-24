from cwic.worker_lock_m07 import guarded_cycle_command
import json
from django.core.management.base import BaseCommand
from django.utils import timezone
from cwic.opportunity_bootstrap056aa import bootstrap
class Command(BaseCommand):
    help='Install dated original opportunity link reviews and scoped public-license seed sources, idempotently.'
    @guarded_cycle_command
    def handle(self,*args,**options):
        self.stdout.write(json.dumps(bootstrap(timezone.now()),sort_keys=True))
