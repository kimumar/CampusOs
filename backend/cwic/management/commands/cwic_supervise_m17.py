import json
import time
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections, OperationalError, InterfaceError
from cwic.worker_recovery_rules_r111 import loop_retry_seconds
from cwic.autonomous_supervision_m17 import supervise


class Command(BaseCommand):
    help = 'Run bounded Campus Walk worker supervision; observations only, no process kill or lease repair.'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')
        parser.add_argument('--interval', type=int, default=300)
        parser.add_argument('--limit', type=int, default=100)

    def handle(self, *args, **options):
        interval = options['interval']
        if not 30 <= interval <= 3600:
            raise CommandError('Interval must be between 30 and 3600 seconds.')
        if not 1 <= options['limit'] <= 150:
            raise CommandError('Limit must be between 1 and 150.')
        failures=0
        while True:
            try:
                close_old_connections()
                result = supervise(limit=options['limit'])
            except (OperationalError, InterfaceError) as exc:
                if not options['loop']:raise
                failures+=1;self.stderr.write('Observer database temporarily unavailable: '+type(exc).__name__)
                time.sleep(loop_retry_seconds(failures));continue
            failures=0
            self.stdout.write(json.dumps(result, sort_keys=True))
            if not options['loop']:
                return
            time.sleep(interval)
