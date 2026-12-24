import signal
import time
import uuid
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.db import close_old_connections, OperationalError, InterfaceError
from cwic.worker_recovery_rules_r111 import loop_retry_seconds
from cwic.host_supervision_m17 import heartbeat_once, host_identity, release_lease


class Command(BaseCommand):
    help = 'Run the independent M17 host heartbeat and fenced supervisor. Observes only; never restarts workers or moves money.'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true', help='Run continuously until interrupted.')
        parser.add_argument('--once', action='store_true', help='Run one heartbeat cycle and exit.')
        parser.add_argument('--interval', type=int, default=30)
        parser.add_argument('--lease-seconds', type=int, default=90)
        parser.add_argument('--stale-seconds', type=int, default=150)

    def handle(self, *args, **options):
        if options['loop'] == options['once']:
            raise CommandError('Choose exactly one of --loop or --once.')
        interval = options['interval']
        if not 10 <= interval <= 120:
            raise CommandError('--interval must be 10..120 seconds.')
        if options['lease_seconds'] < interval * 2:
            raise CommandError('Lease duration must be at least twice the heartbeat interval.')
        host = host_identity()
        instance = uuid.uuid4().hex
        process_id = __import__('os').getpid()
        stopping = {'value': False}

        def stop(*_):
            stopping['value'] = True

        previous = {}
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                previous[sig] = signal.signal(sig, stop)
            except (ValueError, OSError):
                pass

        last = None
        failures = 0
        try:
            while not stopping['value']:
                try:
                    close_old_connections()
                    last = heartbeat_once(host_id=host, instance_id=instance, process_id=process_id,
                        now=timezone.now(), lease_seconds=options['lease_seconds'],
                        stale_seconds=options['stale_seconds'])
                except (OperationalError, InterfaceError) as exc:
                    if options['once']:raise
                    failures+=1
                    self.stderr.write('Host supervisor database temporarily unavailable: '+type(exc).__name__)
                    time.sleep(loop_retry_seconds(failures))
                    continue
                failures=0
                self.stdout.write(self.style.SUCCESS(str(last.get('state', 'observed'))))
                if options['once']:
                    break
                time.sleep(interval)
        finally:
            if last and last.get('state') in ('host_supervisor_leader', 'host_heartbeat_recorded'):
                from cwic.models import HostSupervisorLeaseM17
                for scope in ('global', 'host:' + host):
                    row = HostSupervisorLeaseM17.objects.filter(scope=scope, host_id=host,
                        instance_id=instance, state='active').first()
                    if row:
                        release_lease(scope, host, instance, row.lease_id, row.fencing_token)
            for sig, handler in previous.items():
                try:
                    signal.signal(sig, handler)
                except (ValueError, OSError):
                    pass
