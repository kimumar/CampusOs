import json
from datetime import timedelta
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from campus_gigs.models import MaintenanceRun
from campus_gigs.automation_control035 import worker_lock,settings_now,CONTROL
from campus_gigs.source_registry035 import import_bundled,register_leads
from campus_gigs.discover036 import discover_rotating
from campus_gigs.engine036 import run,audit
from pathlib import Path
class Command(BaseCommand):
    help='Run approved-source paid-only ingestion and recovery, or inspect actual database inventory.'
    def add_arguments(self,p):
        p.add_argument('--audit',action='store_true');p.add_argument('--scheduled',action='store_true');p.add_argument('--force',action='store_true');p.add_argument('--limit',type=int,default=None);p.add_argument('--request-budget',type=int,default=80)
    def handle(self,*args,**opts):
        if opts['audit']:self.stdout.write(json.dumps(audit(),indent=2));return
        if opts['scheduled']:
            from django.core.management import call_command
            call_command('gigs_intelligence037',force=opts['force'],request_budget=min(opts['request_budget'],100),stdout=self.stdout);return
        state=settings_now();limit=opts['limit'] or state['limit'];budget=opts['request_budget']
        if not 1<=limit<=100 or not 1<=budget<=200:raise CommandError('Bounded limits required: 1–100 sources; 1–200 requests per transport')
        if state['paused']:self.stdout.write('Paused by owner');return
        with worker_lock() as locked:
            if not locked:self.stdout.write('Already running');return
            now=timezone.now();MaintenanceRun.objects.filter(task__in=['gigs036','gigs035_source','gigs036_discovery'],status='running',finished_at__isnull=True).update(status='interrupted',finished_at=now)
            prior=MaintenanceRun.objects.filter(task='gigs036',finished_at__isnull=False).order_by('-pk').first();requested=MaintenanceRun.objects.filter(task=CONTROL,details__action='refresh').order_by('-pk').first()
            if opts['scheduled'] and not MaintenanceRun.objects.filter(task='gigs036_discovery',started_at__gte=now-timedelta(days=1)).exists():
                event=MaintenanceRun.objects.create(task='gigs036_discovery')
                try:
                    path=Path(__file__).resolve().parents[2]/'discovery'/'leads036.json'
                    event.details={'bundled':import_bundled(),'new':register_leads(json.loads(path.read_text())['sources'],False),'search':discover_rotating()};event.status='success'
                except Exception as exc:event.details={'error':type(exc).__name__};event.status='failed'
                event.finished_at=timezone.now();event.save()
            self.stdout.write(json.dumps(run(limit,opts['force'] or bool(requested and (not prior or requested.started_at>prior.started_at)),budget),indent=2))
