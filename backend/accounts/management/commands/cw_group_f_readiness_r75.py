"""Read-only Group F local settlement and activation diagnostic, not release approval."""
import json
from django.core.management.base import BaseCommand,CommandError
from cwic.models import ProviderCase055l
from accounts.commercial_audit_r67 import audit_summary
from accounts.case_progress_r74 import progress
from accounts.campaign_case_clearance_r68 import cleared
from accounts.group_f_r75 import activation_ready
from accounts.settlement_exception_r73 import queue

class Command(BaseCommand):
    help='Read-only commercial settlement review; run on an authorized database snapshot.'
    def handle(self,*args,**options):
        audit=audit_summary(exhaustive=True);pending=[]
        for case in ProviderCase055l.objects.exclude(status='expanded').order_by('pk').iterator(chunk_size=100):
            if case.status=='review' and case.snapshot.get('status')=='failed':continue
            if case.snapshot.get('commercial_campaign') and cleared(case):continue
            p=progress(case)
            if case.status!='recorded' or p['remaining']!=0:pending.append(case.pk)
        exceptions=queue(exhaustive=True);unresolved=sum(not x['state'].startswith('Reconciled') for x in exceptions)
        result={'journal_audit_passed':audit['passed'],'journal_conflicts':audit['conflicts'],'unresolved_case_ids':pending,'unresolved_exception_count':unresolved,'activation_configured':activation_ready(),'production_authorized':False,'read_only':True}
        self.stdout.write(json.dumps(result,sort_keys=True))
        if not audit['passed'] or pending or unresolved:raise CommandError('Financial review required; no release approval')
