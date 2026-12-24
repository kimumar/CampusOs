import json,time
from django.core.management.base import BaseCommand
from django.db import close_old_connections, OperationalError, InterfaceError
from cwic.autopilot052 import tick
from cwic.recovery056 import begin_cycle,finish_cycle
from cwic.worker_lock_m07 import cycle_lock
from cwic.worker_recovery_rules_r111 import cycle_outcome,loop_retry_seconds

class Command(BaseCommand):
    help='Run authorized CWIC maintenance/reconciliation and configured feed refresh. No paid calls added.'
    def add_arguments(self,p):p.add_argument('--loop',action='store_true')
    def handle(self,*args,**options):
        failures=0
        while True:
            try:
                close_old_connections()
                from accounts.worker_run056y import tracked, checkpoint, report_outcome, WorkerStop, abandon_scheduled_family
                checkpoint()
                with cycle_lock() as acquired:
                    if not acquired:
                        result={'cycle':'skipped_existing_worker'}
                    else:
                        abandon_scheduled_family('autopilot')
                        token=begin_cycle()
                        with tracked('autopilot'):
                            try:
                                result=tick()
                                checkpoint()
                                if not finish_cycle(token,result):
                                    raise WorkerStop('Autopilot cycle completion fence lost')
                                report_outcome(cycle_outcome(result)[0])
                            except BaseException as exc:
                                # Never overwrite a newer generation or mask the original exception.
                                try:finish_cycle(token,error=type(exc).__name__)
                                except Exception:pass
                                raise
                self.stdout.write(json.dumps(result,sort_keys=True))
                failures=0
                if not options['loop']:return
                time.sleep(60)
            except (OperationalError, InterfaceError) as exc:
                if not options['loop']:raise
                failures+=1
                self.stderr.write('Autopilot database temporarily unavailable: '+type(exc).__name__)
                time.sleep(loop_retry_seconds(failures))
