"""Run from an independent supervisor; does not schedule or execute repairs."""
import json
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from cwic.recovery056 import cycle_health
from cwic.recovery_rules056 import recruitment_cycle_state

class Command(BaseCommand):
    help='Read recorded Autopilot freshness and optionally enforce recruitment cadence.'
    def add_arguments(self,parser):
        parser.add_argument('--require-gigs-within-hours',type=int,default=None)
    def handle(self,*args,**options):
        now=timezone.now();data=cycle_health(now)
        failures=[]
        if data['state'] not in ('recent completed cycle','cycle in progress'):
            failures.append('Autopilot cycle not recently observed')
        hours=options.get('require_gigs_within_hours')
        if hours is not None:
            if not 1<=hours<=168:raise CommandError('Recruitment cadence must be 1–168 hours')
            from campus_gigs.models import MaintenanceRun
            from campus_gigs.heartbeat055k import status
            rows=MaintenanceRun.objects.filter(task='gigs042_worker')
            latest=rows.order_by('-pk').first()
            success=rows.filter(status='success',details__result='cycle_finished',finished_at__isnull=False).order_by('-finished_at').first()
            live=status(latest,now)
            def state(row):
                return recruitment_cycle_state(now,row.started_at if row else None,row.finished_at if row else None,row.status if row else None,(row.details or {}).get('result') if row else None,live['state'],hours)
            current=state(latest);completed=state(success)
            data['recruitment']={'current_state':current,'last_success_state':completed,'required_hours':hours}
            # A paused, skipped or failed tick cannot reset the last-success clock.
            if completed!='recent successful discovery' or current=='stalled or unavailable':failures.append('Recruitment discovery not healthy within configured cadence')
        self.stdout.write(json.dumps(data,sort_keys=True))
        if failures:raise CommandError('; '.join(failures))
