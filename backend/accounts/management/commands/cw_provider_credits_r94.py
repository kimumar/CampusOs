"""Local owner-operated approval/revocation. No external API or payment calls."""
import json
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from accounts.models import ProviderCreditMonthR94, StudentUser
from accounts.provider_credit_rules_r94 import CAPS, valid_policy, window
from accounts.infra_reservation_r97 import lock_gate

class Command(BaseCommand):
    help = 'List current optional provider credit allowances, or explicitly attest a zero-charge allowance/revoke it.'
    def add_arguments(self, p):
        p.add_argument('action', choices=['list','approve','revoke'])
        p.add_argument('--provider', choices=sorted(CAPS))
        p.add_argument('--owner-email')
        p.add_argument('--daily', type=int)
        p.add_argument('--monthly', type=int)
        p.add_argument('--evidence')
        p.add_argument('--confirm-zero-charge-and-hard-provider-cap', action='store_true')
    def handle(self, *args, **o):
        month, _ = window(timezone.now())
        rows = ProviderCreditMonthR94.objects.filter(month=month)
        if o['action']=='list':
            self.stdout.write(json.dumps(list(rows.values('provider','enabled','daily_limit','monthly_limit','consumed','zero_charge')), indent=2))
            return
        if not o['provider'] or not o['owner_email']:
            raise CommandError('Explicit provider and verified owner email required')
        owner=StudentUser.objects.filter(email__iexact=o['owner_email'],is_active=True,is_staff=True,is_superuser=True,email_verified=True).first()
        if not owner:raise CommandError('Verified active owner required')
        from accounts.provider_credit_r94 import change_allowance
        try:
            change_allowance(owner,provider=o['provider'],action=o['action'],daily=o['daily'],monthly=o['monthly'],evidence=o['evidence'],confirmed=o['confirm_zero_charge_and_hard_provider_cap'])
        except ValueError as exc:raise CommandError(str(exc)) from exc
        self.stdout.write('Allowance change recorded. No spending or provider-side settings changed.')
