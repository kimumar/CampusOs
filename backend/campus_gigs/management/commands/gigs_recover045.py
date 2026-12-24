"""Optional standalone bounded recovery, same writer lock as the normal scheduler."""
import json
from django.core.management.base import BaseCommand
from campus_gigs.automation_control035 import worker_lock,settings_now
from campus_gigs.recovery044 import run
from campus_gigs.lifecycle045 import run as sanitize
class Command(BaseCommand):
    help='Run the recruitment backlog recovery and sanitation without new source discovery.'
    def add_arguments(self,p):
        p.add_argument('--cleanup-preview',action='store_true')
    def handle(self,*args,**opts):
        if opts['cleanup_preview']:
            self.stdout.write(json.dumps(sanitize(dry_run=True),indent=2));return
        with worker_lock() as locked:
            if not locked or settings_now()['paused']:
                self.stdout.write('Paused or another recruitment writer is active.');return
            self.stdout.write(json.dumps({'recovery':run(),'sanitation':sanitize()},indent=2))
