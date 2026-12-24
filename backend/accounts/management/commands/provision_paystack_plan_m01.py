from django.core.management.base import BaseCommand,CommandError
from accounts.provider_recovery_m01 import provision
from accounts.commerce_m01 import paystack_mode
from accounts.paystack_service import PaystackUnavailable

class Command(BaseCommand):
    help='Provision or recover one Campus Walk monthly plan. No subscriptions or debits.'
    def add_arguments(self,p):
        p.add_argument('--apply',action='store_true');p.add_argument('--create',action='store_true');p.add_argument('--allow-live',action='store_true')
    def handle(self,*args,**opts):
        if not opts['apply'] or (paystack_mode()=='live' and not opts['allow_live']):raise CommandError('Explicit provider operation authorization required')
        try:plan=provision(create=opts['create'])
        except (ValueError,PaystackUnavailable) as exc:raise CommandError('Plan not verified; inspect the existing provider intent before retrying.') from None
        self.stdout.write('Verified '+paystack_mode()+' plan: '+plan)
