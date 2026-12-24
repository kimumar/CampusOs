from pathlib import Path
import json,shutil
from django.conf import settings
from django.core.management.base import BaseCommand
from cwic.resource_limits_r98 import inventory,MIN_FREE
from cwic.effective_pressure_r124 import pressure_scopes
from cwic.pressure_r116 import host_memory_percent
from cwic.resource_limits_r98 import optional_resource_check

class Command(BaseCommand):
    help='Read-only bounded storage and resource inventory. Never removes evidence.'
    def handle(self,*args,**options):
        root=Path(settings.BASE_DIR).resolve();usage=shutil.disk_usage(root)
        try:
            optional_resource_check();admission='available'
        except (OSError,ValueError):admission='deferred'
        try:scopes=pressure_scopes()
        except (OSError,ValueError):scopes=None
        self.stdout.write(json.dumps({'disk_total_bytes':usage.total,'disk_free_bytes':usage.free,'storage_pressure':usage.free<MIN_FREE,'resources':{'scopes_memory_pids_limit_cpu':scopes,'host_memory_used_percent':host_memory_percent()},'optional_resource_admission':admission,'logs':inventory(root/'logs'),'backup_directory':inventory(root.parent.parent/(root.parent.name+'.campuswalk_backups')),'note':'Directory-level sample only; no invoice or capacity certification'},sort_keys=True))
