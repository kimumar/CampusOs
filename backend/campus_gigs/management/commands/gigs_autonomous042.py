import json
from contextlib import ExitStack
from accounts.worker_run056y import scheduled_kind, tracked, report_outcome, abandon_scheduled_family
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from campus_gigs.models import MaintenanceRun
from campus_gigs.automation_control035 import worker_lock
from campus_gigs.intelligence037 import tick, summary
from campus_gigs.metrics055 import partial_reasons, inventory_snapshot
from campus_gigs.qualification_rules056z import failure_info
from campus_gigs.qualification_db056z import write

class Command(BaseCommand):
    help = "Run one autonomous Campus Gigs discovery, source qualification, verification and publication cycle."

    def add_arguments(self, parser):
        parser.add_argument("--audit", action="store_true")
        parser.add_argument("--force", action="store_true")
        parser.add_argument("--request-budget", type=int, default=50)

    def handle(self, *args, **options):
        if options["audit"]:
            self.stdout.write(json.dumps(summary(), indent=2))
            return
        budget = options["request_budget"]
        if not 1 <= budget <= 100:
            raise CommandError("Request budget must be between 1 and 100.")
        with worker_lock() as locked, ExitStack() as stack:
            if not locked:
                self.stdout.write("Another Campus Gigs worker is already running; this tick was safely skipped.")
                return
            abandon_scheduled_family('daily')
            kind=scheduled_kind()
            if kind in ('daily','weekly'):stack.enter_context(tracked(kind))
            MaintenanceRun.objects.filter(
                task__in=["gigs037_intelligence", "gigs037_discovery", "gigs039_discovery", "gigs042_source_autonomy", "gigs038_search_attempt", "gigs036", "gigs035_source", "gigs042_worker", "gigs044_recovery", "gigs044_recovery_source", "gigs045_recovery_attempt", "gigs045_sanitation", "gigs055j_employer_expansion", "gigs055k_heartbeat"],
                status="running", finished_at__isnull=True,
            ).update(status="abandoned", finished_at=timezone.now())
            event = MaintenanceRun.objects.create(task="gigs042_worker", details={"stage": "starting"})
            def progress(stage):
                from accounts.worker_run056y import checkpoint
                checkpoint()
                event.details = {"stage": stage, "stage_at": timezone.now().isoformat()}
                write(lambda: event.save(update_fields=["details"]))
                self.stdout.write("Campus Gigs stage: " + stage)
                self.stdout.flush()
            try:
                from campus_gigs.heartbeat055k import heartbeat
                with heartbeat(event):
                    result = tick(force=options["force"], budget=budget, progress=progress)
                self.stdout.write(json.dumps(result, indent=2))
                partial=bool(result.get('ingestion',{}).get('counters',{}).get('failed_sources') or result.get('independent_recovery',{}).get('failed') or result.get('independent_recovery',{}).get('source_errors') or result.get('recovery_continuation047',{}).get('failed') or result.get('recovery_continuation047',{}).get('source_errors') or result.get('sanitation',{}).get('errors') or result.get('source_approval',{}).get('failed'))
                reasons = partial_reasons(result)
                event.status = "paused" if result.get("paused") else "idle" if result.get("not_due") else "partial" if partial or reasons else "success"
                event.details = {"stage": "completed", "result": "paused" if result.get("paused") else "not_due" if result.get("not_due") else "cycle_finished", "performance046": result.get('after',{}).get('performance046','not_assessed'), "ingestion046": result.get('ingestion',{}).get('counters',{}), "partial_reasons055": reasons, "stage_at": timezone.now().isoformat()}
                if result.get('source_approval'):
                    event.details['source_qualification056z']=result['source_approval']
                if not result.get('paused') and not result.get('not_due'):
                    event.details['inventory055c']=inventory_snapshot(result.get('after') or {})
                    from campus_gigs.metrics055 import recovery_metrics
                    event.details['recovery055k']={key:recovery_metrics({'counters':result.get(key,{})}) for key in ('independent_recovery','recovery_continuation047') if isinstance(result.get(key),dict)}
                    event.details['legacy055k']=result.get('legacy055k',{})
            except BaseException as exc:
                from accounts.worker_run056y import WorkerStop
                event.status = "interrupted" if isinstance(exc,(WorkerStop,KeyboardInterrupt,SystemExit)) else "failed"
                event.details = {**event.details, **failure_info(exc)}
                raise
            finally:
                event.finished_at = timezone.now()
                write(lambda: event.save(update_fields=["status", "details", "finished_at"]))
            report_outcome(event.status)
