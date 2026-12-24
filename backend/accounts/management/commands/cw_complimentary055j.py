from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from django.utils import timezone
from accounts.models import StudentUser
from accounts.complimentary055j import active_legacy,set_pass

class Command(BaseCommand):
    help='Review active legacy timed passes; explicitly convert to indefinite owner-revocable passes.'
    def add_arguments(self,parser):
        parser.add_argument('--apply',action='store_true')
        parser.add_argument('--owner-id')
        parser.add_argument('--confirm-count',type=int)
    def handle(self,*args,**opts):
        now=timezone.now()
        if not opts['apply']:
            self.stdout.write(str(active_legacy(now).count())+' active legacy timed passes; no changes.')
            return
        with transaction.atomic():
            owner=StudentUser.objects.filter(pk=opts['owner_id'],is_active=True,is_superuser=True).first() if opts['owner_id'] else None
            if not owner:raise CommandError('Explicit active owner ID required')
            ids=list(active_legacy(now).select_for_update().values_list('pk',flat=True))
            if len(ids)!=opts['confirm_count']:raise CommandError('Count changed; review again')
            for pk in ids:set_pass(owner,pk,granted=True)
        self.stdout.write(str(len(ids))+' passes converted; expired passes were not reactivated.')
