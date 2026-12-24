"""Trusted server console enrollment, emergency reset and encrypted seed rotation."""
import secrets,uuid
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from django.utils import timezone
from cwic.models import OwnerMFA,OwnerMFABootstrap,TrustedSession
from cwic.owner_mfa055d import cipher,bootstrap_hash,audit

class Command(BaseCommand):
    help='Issue owner MFA enrollment code or perform explicitly authorized emergency recovery.'
    def add_arguments(self,parser):
        parser.add_argument('email')
        parser.add_argument('--emergency-reset',action='store_true')
        parser.add_argument('--rotate-encryption',action='store_true')
    @transaction.atomic
    def handle(self,*args,**opts):
        user=get_user_model().objects.select_for_update().filter(email__iexact=opts['email'],is_active=True,is_staff=True,email_verified=True).first()
        if not user:raise CommandError('Verified staff account not found')
        row=OwnerMFA.objects.select_for_update().filter(user=user).first()
        if opts['rotate_encryption']:
            if opts['emergency_reset'] or not row:raise CommandError('Cannot rotate encryption')
            row.encrypted_secret=cipher().rotate(row.encrypted_secret.encode()).decode();row.save(update_fields=['encrypted_secret']);audit(user,'trust.owner_mfa_encryption_rotated');return
        if row and not opts['emergency_reset']:raise CommandError('Already enrolled; use authenticated recovery or explicit emergency reset')
        if opts['emergency_reset']:
            if input('Type RESET '+str(user.pk)+' to confirm authorized emergency recovery: ')!='RESET '+str(user.pk):raise CommandError('Cancelled')
            if row:row.delete()
            # Password and existing browser credentials are invalidated before re-enrollment.
            user.set_unusable_password();user.save(update_fields=['password'])
            TrustedSession.objects.filter(user=user,revoked_at__isnull=True).update(revoked_at=timezone.now())
            audit(user,'trust.owner_mfa_emergency_reset')
        code=secrets.token_urlsafe(24)
        OwnerMFABootstrap.objects.update_or_create(user=user,defaults={'digest':bootstrap_hash(user,code),'expires_at':timezone.now()+timedelta(minutes=15),'attempts':0})
        audit(user,'trust.owner_mfa_enrollment_authorized')
        self.stdout.write('One-use enrollment code (15 minutes): '+code)
        if opts['emergency_reset']:self.stdout.write('Set a new password through the trusted server console before enrollment. Do not log or share the code.')
