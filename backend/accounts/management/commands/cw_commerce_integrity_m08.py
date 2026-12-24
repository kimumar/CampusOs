"""Read-only aggregate invariant scan; not provider reconciliation or audit certification."""
import json
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F, Count, Q
from accounts.models import CommerceReceiptM01, StudentCommissionM01, StudentWithdrawalM01, GoogleOrderM01, StudentUser, ReferralAttribution
from accounts.personal_policy_m13 import expected_amount
from accounts.commerce_m01 import commission_status
from accounts.withdrawals_m01 import wallet
from cwic.access056 import decisions
from cwic.subscription_rules055i import PAID_ONLY
from django.utils import timezone

class Command(BaseCommand):
    help='Read-only aggregate scan of receipt ownership, sandbox exclusion, reward limits and payouts.'
    def handle(self,*args,**opts):
        issues={
            'receipt_payment_owner_mismatch':CommerceReceiptM01.objects.filter(payment__isnull=False).exclude(user_id=F('payment__user_id')).count(),
            'sandbox_commissions':StudentCommissionM01.objects.filter(receipt__sandbox=True).count(),
            'unverified_live_paystack_receipts':CommerceReceiptM01.objects.filter(provider='paystack',sandbox=False).filter(Q(payment__isnull=True)|Q(payment__verified=False)).count(),
            'self_referrals':StudentCommissionM01.objects.filter(referrer_id=F('receipt__user_id')).count(),
            'partner_overlap':StudentCommissionM01.objects.filter(receipt__user_id__in=ReferralAttribution.objects.values('user_id')).count(),
            'receipt_amount_mismatch':CommerceReceiptM01.objects.filter(payment__isnull=False).exclude(amount_kobo=F('payment__amount_ngn')*100).count(),
            'duplicate_referral_periods':StudentCommissionM01.objects.values('receipt__user_id','period').annotate(n=Count('pk')).filter(n__gt=1).count(),
            'withdrawals_below_minimum':StudentWithdrawalM01.objects.filter(amount_kobo__lt=F('minimum_kobo_at_request')).count(),
            'paid_without_bank_evidence':StudentWithdrawalM01.objects.filter(state='paid',bank_movement__isnull=True).count(),
            'unpaid_with_bank_evidence':StudentWithdrawalM01.objects.exclude(state='paid').filter(bank_movement__isnull=False).count(),
            'google_invalid_period':GoogleOrderM01.objects.filter(service_end__lte=F('service_start')).count(),
            'google_refund_above_amount':GoogleOrderM01.objects.filter(refund_kobo__gt=F('amount_kobo')).count(),
        }
        from accounts.withdrawal_policy_m14 import reservation_minimum
        bad_minimum=0
        for request in StudentWithdrawalM01.objects.select_related('minimum_activation__policy').iterator(chunk_size=200):
            try:reservation_minimum(request)
            except ValueError:bad_minimum+=1
        issues['withdrawal_minimum_evidence_mismatch']=bad_minimum
        invalid=0;settlement_review=0
        for row in StudentCommissionM01.objects.select_related('receipt').iterator(chunk_size=200):
            if row.amount_kobo!=expected_amount(row):invalid+=1
            if commission_status(row)!='settlement_matched_review':settlement_review+=1
        issues['commission_schedule_mismatch']=invalid
        # Wallet calculation is the actual server-side settlement/withdrawal rule.
        # Debt after refunds is a review signal, not evidence that an illegal payout occurred.
        exposure=0
        for user in StudentUser.objects.filter(pk__in=StudentWithdrawalM01.objects.values('referrer_id')).iterator(chunk_size=100):
            w=wallet(user)
            if w['paid_kobo']+w['reserved_kobo']>w['qualified_kobo']:exposure+=1
        now=timezone.now();unverified_leak=paid_leak=0
        for user in StudentUser.objects.all().iterator(chunk_size=100):
            d=decisions(user,now);features=d['features']
            if (not user.is_active or not user.email_verified) and any(features.values()):unverified_leak+=1
            if not d['paid_access'] and any(features.get(f,False) for f in PAID_ONLY):paid_leak+=1
        issues.update({'unverified_feature_access':unverified_leak,'nonpaid_premium_access':paid_leak})
        report={'wallet_exposure_accounts_for_review':exposure,'findings':issues,'commissions_not_matched_for_settlement_review':settlement_review,'scope':'read-only aggregate database checks; run against quiesced snapshot for consistent counts','provider_acceptance':False,'production_authorized':False}
        self.stdout.write(json.dumps(report,sort_keys=True))
        if any(issues.values()):raise CommandError('Commerce integrity findings require review')
