import json
from django.core.management.base import BaseCommand,CommandError
from cwic.trial_retirement055h import audit_retirement
class Command(BaseCommand):
    help='Audit previous trial-key coverage; maintenance-only retirement, never deletes identity rows.'
    def add_arguments(self,parser):
        parser.add_argument('fingerprint');parser.add_argument('--apply',action='store_true');parser.add_argument('--confirm-maintenance',action='store_true');parser.add_argument('--limit',type=int,default=100000)
    def handle(self,*args,**options):
        if options['apply'] and not options['confirm_maintenance']:raise CommandError('Stop all web and worker writers, verify backup, and explicitly confirm maintenance first')
        try:result=audit_retirement(options['fingerprint'],apply=options['apply'],limit=options['limit'])
        except ValueError as exc:raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(result,sort_keys=True))
        if options['apply']:self.stdout.write('Remove the retired key from all runtime configurations before restarting. No trial ledger rows were deleted.')
