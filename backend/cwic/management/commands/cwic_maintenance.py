from cwic.worker_lock_m07 import guarded_cycle_command
import json
from django.core.management.base import BaseCommand
from cwic.operations import maintenance,overview
class Command(BaseCommand):
    help='Perform bounded, non-destructive CWIC expiry maintenance; output aggregate metrics.'
    @guarded_cycle_command
    def handle(self,*args,**options):self.stdout.write(json.dumps({'maintenance':maintenance(),'overview':overview()},sort_keys=True))
