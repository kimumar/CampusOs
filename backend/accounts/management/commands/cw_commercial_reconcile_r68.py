"""Read-only exhaustive local financial source reconciliation; no repair."""
import json
from django.core.management.base import BaseCommand,CommandError
from accounts.commercial_audit_r67 import audit_summary

class Command(BaseCommand):
    help='Reconcile all local M15 agreements and direct invoices against journal/source evidence (read only).'
    def handle(self,*args,**options):
        result=audit_summary(exhaustive=True)
        self.stdout.write(json.dumps(result,sort_keys=True))
        if not result['passed']:raise CommandError('Commercial conflicts require reviewed reconciliation')
