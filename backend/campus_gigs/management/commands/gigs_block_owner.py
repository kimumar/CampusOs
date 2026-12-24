from campus_gigs.legacy_fence_r98 import guarded_command
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.db import transaction
from campus_gigs.models import JobOpportunity
from campus_gigs.auto_rules import BLOCKED_MONIEPOINT_TITLES

class Command(BaseCommand):
    help = 'Deactivate owner-blocked jobs without requiring a remote discovery refresh.'
    @guarded_command
    def handle(self, *args, **kwargs):
        q=Q()
        for title in BLOCKED_MONIEPOINT_TITLES:
            q |= Q(title__iexact=title)
        with transaction.atomic():
            changed = JobOpportunity.objects.filter(active=True, employer__iexact='Moniepoint').filter(q).update(active=False)
        self.stdout.write(self.style.SUCCESS(f'Owner-blocked jobs deactivated: {changed}'))
