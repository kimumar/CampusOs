"""Read-only status report; not a release gate or a substitute for native validation."""
import json
from django.core.management.base import BaseCommand
from accounts.models import BusinessPolicyM09,AmbassadorApplicationM12,AmbassadorAppointmentM12,CommercialLeadM15,CampusBusinessSettings
from accounts.business_m09 import current
from accounts.business_reconciliation_rules_m17 import compare_prices

class Command(BaseCommand):
    help='Read planning policy and recruitment counts; no network or financial writes.'
    def handle(self,*args,**options):
        v,p=current();b=CampusBusinessSettings.objects.filter(pk=1).first()
        status={'effective_planning_revision':v.pk if v else None,'published_revisions':BusinessPolicyM09.objects.count(),
            'application_count':AmbassadorApplicationM12.objects.count(),'appointment_count':AmbassadorAppointmentM12.objects.count(),'lead_count':CommercialLeadM15.objects.count(),
            'prices':compare_prices(p,b.monthly_intro_price_ngn*100 if b else 30000,b.monthly_price_ngn*100 if b else p['monthly_price_kobo'],b.monthly_sales_enabled if b else True),
            'financial_activation':False,'installation_authorized':False,'provider_verified':False,'source_complete':False}
        self.stdout.write(json.dumps(status,sort_keys=True))
