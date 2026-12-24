from datetime import timedelta
from django.core.management.base import BaseCommand,CommandError
from django.db.models import Count
from django.utils import timezone
from cwic.models import DomainEvent,TrustedSession,TrustedDevice,TrustIntegrity

class Command(BaseCommand):
    help='Read-only aggregate Trust security report. Never prints identifiers or credentials.'
    def add_arguments(self,parser):parser.add_argument('--days',type=int,default=7)
    def handle(self,*args,**options):
        days=options['days']
        if not 1<=days<=90:raise CommandError('Choose 1–90 days')
        now=timezone.now();events=DomainEvent.objects.filter(kind__startswith='trust.',created_at__gte=now-timedelta(days=days))
        for row in events.values('kind').annotate(count=Count('id')).order_by('kind')[:100]:self.stdout.write(f"{row['kind']}: {row['count']}")
        self.stdout.write(f"Active device records: {TrustedDevice.objects.filter(revoked_at__isnull=True).count()}")
        self.stdout.write(f"Active sessions: {TrustedSession.objects.filter(revoked_at__isnull=True,expires_at__gt=now,device__revoked_at__isnull=True).count()}")
        self.stdout.write(f"Current integrity records: {TrustIntegrity.objects.filter(expires_at__gt=now,session__revoked_at__isnull=True,session__expires_at__gt=now,session__device__revoked_at__isnull=True).count()}")
