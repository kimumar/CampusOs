from cwic.worker_lock_m07 import guarded_cycle_command
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from cwic.source_fetch051 import worklife_rows
from cwic.shared_source055n import retrieve
from cwic.source_cache_rules056 import scope_key
import json
from cwic.models import WorkLifeTool
from cwic.student_rules056 import catalogue_review
import os
from accounts.worker_run056y import checkpoint
class Command(BaseCommand):
    help='Refresh WorkLife from an explicitly configured public JSON catalogue. Dry run by default.'
    def add_arguments(self,p):p.add_argument('--apply',action='store_true');p.add_argument('--reviewed-removals',default='')
    @guarded_cycle_command
    def handle(self,*args,**options):
        url=os.environ.get('CW_WORKLIFE_CATALOGUE_URL')
        if not url:raise CommandError('Configure the actual WorkLife public catalogue URL first.')
        try:rows=worklife_rows(json.loads(retrieve(url,{'worklife-tools.online'},'json',fresh=True,scope=scope_key('worklife',url,['worklife-tools.online']))))
        except (ValueError,OSError) as e:raise CommandError('Catalogue validation or retrieval failed; existing rows unchanged.') from e
        checkpoint()
        with transaction.atomic():
            active=list(WorkLifeTool.objects.select_for_update().filter(active=True).values_list('tool_id',flat=True))
            removals,digest=catalogue_review(rows,active)
            self.stdout.write(f'Removal count: {len(removals)}; review digest: {digest}')
            if removals:self.stdout.write('Removal IDs: '+', '.join(removals))
            if options['apply']:
                if removals and options['reviewed_removals']!=digest:
                    raise CommandError('Review the removal list and supply its current digest. Existing rows unchanged.')
                existing=WorkLifeTool.objects.in_bulk([r['tool_id'] for r in rows],field_name='tool_id')
                for row in rows:
                    key=row['tool_id'];old=existing.get(key);fields={k:v for k,v in row.items() if k!='tool_id'}
                    if old is None:WorkLifeTool.objects.create(**row)
                    else:
                        changed={k:v for k,v in fields.items() if getattr(old,k)!=v}
                        if changed:WorkLifeTool.objects.filter(pk=old.pk).update(**changed)
                WorkLifeTool.objects.filter(active=True).exclude(tool_id__in=[r['tool_id'] for r in rows]).update(active=False)
                checkpoint()
        self.stdout.write(f'{len(rows)} validated catalogue entries; applied={options["apply"]}')
