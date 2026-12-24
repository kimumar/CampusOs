"""Remove old pseudonymous visit rows; run in maintenance schedule."""
from cwic.worker_lock_m07 import guarded_cycle_command
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from accounts.models import ReferralLinkVisit

class Command(BaseCommand):
    help = 'Delete anonymized referral visitor entries older than 90 days.'

    @guarded_cycle_command
    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=90)
        deleted, _ = ReferralLinkVisit.objects.filter(first_seen__lt=cutoff).delete()
        self.stdout.write(f'Deleted {deleted} obsolete referral visit rows.')
