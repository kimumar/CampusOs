from cwic.worker_lock_m07 import guarded_cycle_command
from django.core.management.base import BaseCommand
from django.utils import timezone
from cwic.models import BrowserIdentityFlow
class Command(BaseCommand):
    help='Delete expired, ephemeral browser login handoffs in bounded batches.'
    @guarded_cycle_command
    def handle(self,*args,**options):
        ids=list(BrowserIdentityFlow.objects.filter(expires_at__lte=timezone.now()).order_by('expires_at').values_list('pk',flat=True)[:1000])
        count,_=BrowserIdentityFlow.objects.filter(pk__in=ids,expires_at__lte=timezone.now()).delete()
        self.stdout.write(f'Expired browser handoffs removed: {count}')
