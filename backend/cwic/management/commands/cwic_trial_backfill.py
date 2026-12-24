"""Seed identity history before enabling the new trial gate. No trial dates changed."""
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.core.management.base import BaseCommand
from cwic.models import ExternalIdentity
from cwic.trial_identity055e import record_existing
class Command(BaseCommand):
    help='Record existing verified trial identities without modifying existing entitlements.'
    def handle(self,*args,**options):
        count=0
        for user in get_user_model().objects.filter(email_verified=True).filter(Q(trial_started_at__isnull=False)|Q(trial_expires_at__isnull=False)).order_by('trial_started_at','pk').iterator(chunk_size=500):
            record_existing(user)
            for identity in ExternalIdentity.objects.filter(user=user):record_existing(user,identity.provider,identity.subject)
            count+=1
        self.stdout.write(f'Processed {count} existing trial accounts; no access dates changed.')
