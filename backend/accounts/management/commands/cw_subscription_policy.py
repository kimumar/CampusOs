import json
from django.core.management.base import BaseCommand,CommandError
from django.contrib.auth import get_user_model
from accounts.models import CampusBusinessSettings
from accounts.subscription055i import values,apply_policy
from cwic.subscription_rules055i import APPROVED

class Command(BaseCommand):
    help='Preview approved subscription policy; explicit console owner approval and expected current policy required to apply.'
    def add_arguments(self,p):
        p.add_argument('--apply',action='store_true');p.add_argument('--owner');p.add_argument('--expected');p.add_argument('--reason')
    def handle(self,*args,**opts):
        current=values(CampusBusinessSettings.current())
        self.stdout.write(json.dumps({'current':current,'approved_target':APPROVED},sort_keys=True))
        if not opts['apply']:return
        if not all(opts[k] for k in ('owner','expected','reason')):raise CommandError('Owner, expected JSON and reason required')
        try:
            actor=get_user_model().objects.get(email__iexact=opts['owner'],is_active=True,is_superuser=True)
            row=apply_policy(actor,APPROVED,json.loads(opts['expected']),opts['reason'])
        except Exception as exc:raise CommandError('Policy not applied: '+type(exc).__name__) from exc
        self.stdout.write('Revision '+str(row.pk) if row else 'Already matches approved policy')
