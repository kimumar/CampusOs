from cwic.worker_lock_m07 import guarded_cycle_command
from pathlib import Path
import json
from django.core.management.base import BaseCommand,CommandError
from cwic.registry_rules055n import reviewed_rows
from cwic.registry055n import apply_registry
class Command(BaseCommand):
    help='Validate owner-reviewed curriculum JSON; apply only with the exact reviewed SHA256.'
    def add_arguments(self,p):
        p.add_argument('document');p.add_argument('--apply-digest')
    def handle(self,*args,**options):
        if not options.get('apply_digest'):return self._run(*args,**options)
        return self._guarded(*args,**options)
    @guarded_cycle_command
    def _guarded(self,*args,**options):return self._run(*args,**options)
    def _run(self,*args,**options):
        try:
            with Path(options['document']).open('rb') as handle:raw=handle.read(1024*1024+1)
            uni,rows,digest=reviewed_rows(raw)
            result={'university':uni,'course_count':len(rows),'sha256':digest}
            if options['apply_digest']:result=apply_registry(raw,options['apply_digest'])
        except (OSError,ValueError) as exc:raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(result))
