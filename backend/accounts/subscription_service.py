"""Server-only paid access activation. Never call from an untrusted client."""
import calendar
from decimal import Decimal
from django.db.models import Sum
from .reward_policy050 import capped_reward
from .plan_rules056 import PLANS
from django.db import transaction
from django.utils import timezone

from .models import SubscriptionPayment, ReferralAttribution, ReferralReward, CampusBusinessSettings


def _journal(payment):
    from django.conf import settings as conf
    if getattr(conf,'CWIC_CANDIDATE_ENABLED',False):
        from cwic.finance052 import post_verified_payment
        post_verified_payment(payment)
    return payment


def _add_months(date, months):
    month_zero = date.month - 1 + months
    year = date.year + month_zero // 12
    month = month_zero % 12 + 1
    return date.replace(year=year, month=month,
                        day=min(date.day, calendar.monthrange(year, month)[1]))


@transaction.atomic
def verify_recorded_payment(payment_id, *, provider_confirmed=False, renewal_anchor=None, renewal_invoice_id=None):
    """Staff must independently verify bank/provider settlement before calling."""
    payment = SubscriptionPayment.objects.select_for_update().select_related("user").get(pk=payment_id)
    from .payment_guard034 import is_opay_reference
    opay_live=is_opay_reference(payment.external_reference)
    if opay_live:
        from .opay_live_m51a import require_live_evidence
        if provider_confirmed is not True:raise ValueError('Independent OPay confirmation required')
        require_live_evidence(payment)
    if payment.verified:
        return payment
    if type(payment.amount_ngn) is not int or payment.amount_ngn <= 0:
        raise ValueError("Positive payment amount required")
    if type(provider_confirmed) is not bool:
        raise ValueError("Invalid provider confirmation")
    from django.conf import settings as conf
    from .provider_rules056 import activation_allowed
    # Only the internal verified-renewal path may use a provider-generated reference.
    invoice_bound = False
    if provider_confirmed is True and renewal_anchor is not None and renewal_invoice_id is not None and payment.plan == 'monthly' and payment.pricing_basis == 'standard':
        from .models import PaystackRenewalInvoiceM01
        invoice=PaystackRenewalInvoiceM01.objects.select_related('renewal').filter(pk=renewal_invoice_id,transaction_reference=payment.external_reference,renewal__user_id=payment.user_id,renewal__receipt__sandbox=False,payment__isnull=True,state__in=['pending','running','processing']).first()
        invoice_bound=bool(invoice and invoice.renewal.plan_amount_verified and payment.quoted_amount_ngn==payment.amount_ngn==invoice.renewal.plan_amount_kobo//100)
    if not opay_live and not invoice_bound and not activation_allowed(provider_only=getattr(conf,"CW_SUBSCRIPTION_PROVIDER_ONLY",False),provider_confirmed=provider_confirmed,reference=payment.external_reference,quoted_amount=payment.quoted_amount_ngn):
        raise ValueError("Provider-confirmed checkout required; existing verified rights are unchanged")
    settings = CampusBusinessSettings.current()
    plan = PLANS.get(payment.plan)
    if plan is None: raise ValueError("Unknown recorded subscription plan")
    user = payment.user.__class__.objects.select_for_update().get(pk=payment.user_id)
    if payment.pricing_basis not in ("legacy", "intro", "standard"):
        raise ValueError("Unknown payment pricing basis")
    if payment.pricing_basis != "legacy":
        if payment.plan != "monthly" or not provider_confirmed or payment.quoted_amount_ngn is None:
            raise ValueError("Verified provider quote required for new monthly offer")
        if payment.pricing_basis == "intro":
            from .commercial_m01 import prior_paid
            from .commercial_rules_m01 import verified_intro_can_activate
            if not verified_intro_can_activate(prior_paid=prior_paid(user), provider_confirmed=provider_confirmed, quoted=payment.quoted_amount_ngn, amount=payment.amount_ngn):
                raise ValueError("Introductory settlement conflict; reconcile payment before activation")
    expected = getattr(settings, plan.key + "_price_ngn")
    if provider_confirmed and payment.quoted_amount_ngn is not None:
        expected = payment.quoted_amount_ngn
    if expected is None or payment.amount_ngn != expected:
        raise ValueError("Subscription amount does not match the selected plan")
    now = timezone.now()
    # An independently confirmed late checkout must not silently stack across
    # providers. Keep the quote unresolved for owner reconciliation instead.
    if provider_confirmed and payment.pricing_basis!='legacy':
        # The initial checkout guard is insufficient for a late provider success
        # after a formerly retryable quote. Under the account lock, refuse new
        # activation while an OPay reservation is unresolved. Existing verified
        # payments returned above remain idempotent and untouched.
        from .opay_checkout_m51a import pending as opay_pending
        if opay_pending(user,exclude_payment_id=payment.pk if opay_live else None):
            raise ValueError('Conflicting OPay reservation; payment requires review')
        from .models import GooglePurchaseReservationM01,CommerceReceiptM01,CommerceRenewalM01
        if (GooglePurchaseReservationM01.objects.filter(user=user,state='open').exists() or
            CommerceReceiptM01.objects.filter(user=user,provider='google',sandbox=False).exclude(state__in=['SUBSCRIPTION_STATE_EXPIRED','SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED','SUPERSEDED']).exists() or
            (user.google_paid_until and user.google_paid_until>now)):
            raise ValueError('Conflicting store purchase; payment requires review')
        if not invoice_bound and CommerceRenewalM01.objects.filter(user=user,receipt__sandbox=False).exclude(state='cancelled').exists():
            raise ValueError('Conflicting recurring agreement; payment requires review')
        if opay_live and (user.has_complimentary_access or (user.paid_until and user.paid_until>now)):
            raise ValueError('Existing access or late competing settlement; review OPay payment')
        if not opay_live and CommerceReceiptM01.objects.filter(user=user,provider='opay',sandbox=False,state='verified',expires_at__gt=now).exists():
            raise ValueError('Active OPay period; review competing payment')
    start = max(now, user.paid_until) if user.paid_until else now
    if renewal_anchor is not None:
        if not provider_confirmed or payment.plan!='monthly' or payment.pricing_basis!='standard' or user.paid_until!=renewal_anchor:
            raise ValueError('Renewal period anchor mismatch')
        start=renewal_anchor
    user.paid_until = _add_months(start, plan.months)
    user.save(update_fields=["paid_until"])
    payment.verified = True
    payment.verified_at = now
    payment.checkout_resolution = "settled"
    payment.service_starts_at = start
    payment.service_ends_at = user.paid_until
    payment.save(update_fields=["verified", "verified_at", "service_starts_at", "service_ends_at", "checkout_resolution"])
    attribution = ReferralAttribution.objects.filter(user=user).select_related("partner").first()
    # Verified paid transactions are the only commissionable events. Never reward trials,
    # complimentary accounts or re-verification of the same external payment reference.
    if attribution and attribution.partner.commissions_enabled and not user.has_complimentary_access and attribution.partner.owner_user_id != user.pk:
        if attribution.reward_program == "extended6":
            first = SubscriptionPayment.objects.filter(user=user, verified=True).order_by("verified_at", "pk").first()
            if not first or not first.verified_at:
                raise ValueError("Missing verified payment history")
            # Serialized under the user row lock; paid service intervals never overlap.
            prior = ReferralReward.objects.filter(user=user).aggregate(total=Sum("amount_ngn"))["total"] or Decimal(0)
            kobo = capped_reward(first.verified_at, start, user.paid_until, payment.plan, previously_earned_kobo=int(prior*100))
            if kobo:
                period = SubscriptionPayment.objects.filter(user=user,verified=True).count()
                ReferralReward.objects.get_or_create(payment=payment,defaults={"user":user,"partner":attribution.partner,"period_index":period,"amount_ngn":Decimal(kobo)/100})
            return _journal(payment)
        # Count VERIFIED transactions of the SAME plan; monthly and quarterly
        # have independent commission ladders. No reward for later quarters.
        plan_ids = list(SubscriptionPayment.objects.filter(
            user=user, verified=True, plan=payment.plan).order_by(
            "verified_at", "pk").values_list("pk", flat=True))
        period = plan_ids.index(payment.pk) + 1
        tiers = (300, 200, 100) if payment.plan == "monthly" else (600,)
        if period <= len(tiers):
            partner = attribution.partner
            # Explicit per-partner overrides apply to the first relevant event only;
            # zero means no reward, never change previously earned rewards.
            override = (partner.monthly_commission_override_ngn if payment.plan == "monthly"
                        else partner.quarterly_commission_override_ngn)
            commission = tiers[period - 1] if override is None or period != 1 else override
            if commission > 0:
                ReferralReward.objects.get_or_create(payment=payment, defaults={
                    "user": user, "partner": partner, "period_index": period,
                    "amount_ngn": commission,
                })
    return _journal(payment)
