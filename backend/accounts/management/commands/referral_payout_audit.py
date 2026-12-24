"""Read-only monitoring for verified commission payouts. No transfers initiated."""
from django.core.management.base import BaseCommand
from accounts.models import ReferralReward, ReferralPartner


class Command(BaseCommand):
    help = 'Report referral payout liabilities and overdue rewards; never transfers funds.'

    def handle(self, *args, **options):
        pending = list(ReferralReward.objects.filter(paid_out=False).select_related('payment', 'partner'))
        overdue = [reward for reward in pending if reward.payout_overdue]
        self.stdout.write(f'REFERRAL PAYOUT AUDIT: pending={len(pending)} overdue={len(overdue)} owed_ngn={sum(r.amount_ngn for r in pending)}')
        for reward in overdue[:100]:
            self.stdout.write(f'OVERDUE: reward_id={reward.pk} partner={reward.partner.code} period={reward.period_index} amount_ngn={reward.amount_ngn} due={reward.payout_due_at.date()}')
        if overdue:
            self.stderr.write(self.style.WARNING('ACTION REQUIRED: overdue payouts; public holiday adjustments may apply.'))
