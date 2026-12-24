"""Versioned owner/student dashboard snapshots backed by authoritative Django records.

Read-only: no financial posting, access grant, provider call or cache of private data.
All monetary values are integer kobo and explicitly labelled.
"""
from datetime import timedelta
from django.conf import settings
from django.db.models import Count
from django.db import transaction
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from .dashboard_sync_rules_m16 import SCHEMA_VERSION, DEFAULT_STALE_SECONDS, snapshot_digest, json_safe
from .owner_views056 import owner


class PolicySnapshotChanged(ValueError):
    pass


def _group_counts(queryset, field):
    return {str(row[field]): int(row['n']) for row in queryset.values(field).annotate(n=Count('pk')).order_by(field)}


def _stringify_kobo(value):
    if isinstance(value, dict):
        return {key: (str(item) if key.endswith('_kobo') and type(item) is int else _stringify_kobo(item)) for key, item in value.items()}
    if isinstance(value, list):
        return [_stringify_kobo(item) for item in value]
    return value



def _business_settings():
    from .models import CampusBusinessSettings
    # Read-only fallback: do not call current(), which creates the singleton on a GET.
    return CampusBusinessSettings.objects.filter(pk=1).first() or CampusBusinessSettings()

def _sum(queryset, field):
    from django.db.models import Sum
    return int(queryset.aggregate(value=Sum(field))['value'] or 0)


def owner_snapshot(now=None):
    from django.db.models import Count, Sum
    from .models import (
        StudentUser, CampusBusinessSettings, SubscriptionPayment, StudentCommissionM01,
        StudentWithdrawalM01, AmbassadorAppointmentM12,
        AmbassadorApplicationM12, RewardLedgerEntryM14, RewardLedgerReversalM14,
        RewardReviewCaseM14, RewardEvidenceProcessingM14, RewardEvidenceCaptureAttemptM13,
        SettledPaymentEvidenceM13, CampusRevenueBatchM14, AnnualProfitShareCloseM14,
        CommercialLeadM15, CommercialAgreementM15, CommercialSettlementM15,
        CommercialRefundM15, CommercialPromotionM15, CommercialPromotionRedemptionM15,
        ProviderPriceChangeM10, BusinessPolicySyncM09, ProviderHistoryObservationM13, ProviderHistoryScanM13, StudentReferralAttribution, StudentReferralCode,
    )
    from cwic.models import OperationRun, HostSupervisorLeaseM17
    from .business_m09 import current
    from .financial_core_m14 import ledger_dashboard, activation_for
    now = now or timezone.now()
    from .policy_runtime_m09 import prospective_display
    policy, policy_config, config = prospective_display(_business_settings(),now)
    from .policy_runtime_m09 import status as policy_sync_status, effective_consumer_status
    from .provider_prices_m10 import provider_status
    from .scheduled_policy_m09_r31 import status as scheduled_status,last_result
    policy_payload = {
        'scheduled_policy': scheduled_status(),
        'last_scheduled_result': last_result(),
        'id': policy.pk if policy else None,
        'effective_at': policy.effective_at.isoformat() if policy else None,
        'configuration_sha256': snapshot_digest({'configuration': policy_config}),
        'consumer_sync': policy_sync_status(policy.pk if policy else None),
        'effective_consumer_checks':effective_consumer_status(),
        'provider_price_sync': provider_status(policy.pk if policy else None),
    }

    students = StudentUser.objects.filter(is_staff=False, is_superuser=False)
    payments = SubscriptionPayment.objects.all()
    verified_payments = payments.filter(verified=True)
    appointments = AmbassadorAppointmentM12.objects.all()
    from .business_m09 import institution_eligible
    appointment_rows = list(appointments.select_related('university', 'user'))
    active_service_rows = [row for row in appointment_rows if row.state == 'active' and row.service_until and row.service_until > now and institution_eligible(row)]
    applications = AmbassadorApplicationM12.objects.all()
    withdrawals = StudentWithdrawalM01.objects.all()
    commissions = StudentCommissionM01.objects.all()
    leads = CommercialLeadM15.objects.all()
    agreements = CommercialAgreementM15.objects.all()
    settlements = CommercialSettlementM15.objects.all()
    refunds = CommercialRefundM15.objects.all()
    promotions = CommercialPromotionM15.objects.all()
    promotion_redemptions = CommercialPromotionRedemptionM15.objects.all()
    provider_price_changes = ProviderPriceChangeM10.objects.filter(policy=policy) if policy else ProviderPriceChangeM10.objects.none()
    provider_history_observations=ProviderHistoryObservationM13.objects.all()
    provider_history_scans=ProviderHistoryScanM13.objects.all()

    ledger = ledger_dashboard()
    total_accrued = sum(row['accrued_kobo'] for row in ledger.values())
    total_reversed = sum(row['reversed_kobo'] for row in ledger.values())
    total_net = sum(row['net_kobo'] for row in ledger.values())

    reward_activations = {}
    for name in ('personal_ledger', 'achievement', 'campus', 'profit', 'unified_withdrawals'):
        activation = activation_for(name, now)
        reward_activations[name] = {
            'enabled': bool(activation),
            'activation_id': activation.pk if activation else None,
            'policy_id': activation.policy_id if activation else None,
            'effective_at': activation.effective_at.isoformat() if activation else None,
        }

    withdrawal_states = {}
    for row in withdrawals.values('state').annotate(count=Count('pk'), amount=Sum('amount_kobo')).order_by('state'):
        withdrawal_states[row['state']] = {'count': int(row['count']), 'amount_kobo': int(row['amount'] or 0)}

    personal_commission_states = {}
    for row in commissions.values('state').annotate(count=Count('pk'), amount=Sum('amount_kobo')).order_by('state'):
        personal_commission_states[row['state']] = {'count': int(row['count']), 'amount_kobo': int(row['amount'] or 0)}

    campus_pool = _sum(CampusRevenueBatchM14.objects.all(), 'pool_kobo')
    campus_unallocated = _sum(CampusRevenueBatchM14.objects.all(), 'unallocated_kobo')
    profit_pool = _sum(AnnualProfitShareCloseM14.objects.all(), 'pool_kobo')

    operations = list(OperationRun.objects.order_by('task').values(
        'task', 'last_success', 'next_due', 'lease_until', 'failures', 'last_error')[:150])
    active_lease_count = sum(1 for row in operations if row['lease_until'] and row['lease_until'] > now)
    try:
        host_agents = list(HostSupervisorLeaseM17.objects.filter(scope__startswith='host:').order_by('host_id').values(
            'host_id', 'process_id', 'instance_id', 'fencing_token', 'heartbeat_at', 'lease_until', 'state')[:100])
        host_supervision_schema_available = True
    except Exception as exc:
        from django.db import DatabaseError
        if not isinstance(exc, DatabaseError):
            raise
        host_agents = []
        host_supervision_schema_available = False
    host_agent_rows = [{
        'host_id': row['host_id'], 'process_id': int(row['process_id']),
        'fencing_token': int(row['fencing_token']), 'state': row['state'],
        'heartbeat_at': row['heartbeat_at'].isoformat(),
        'lease_until': row['lease_until'].isoformat(),
        'fresh': row['state'] == 'active' and row['lease_until'] > now,
    } for row in host_agents]
    operation_rows = [{
        'task': row['task'],
        'last_success': row['last_success'].isoformat() if row['last_success'] else None,
        'next_due': row['next_due'].isoformat() if row['next_due'] else None,
        'lease_until': row['lease_until'].isoformat() if row['lease_until'] else None,
        'failures': int(row['failures']),
        'error_class': row['last_error'],
    } for row in operations]

    active_paid = students.filter(paid_until__gt=now).count()
    active_google = students.filter(google_paid_until__gt=now).count()
    active_sponsored = students.filter(sponsored_until__gt=now).count()
    active_ambassador = students.filter(ambassador_until__gt=now).count()
    active_complimentary = students.filter(complimentary_until__gt=now).count() + students.filter(complimentary_lifetime=True).count()
    active_trials = students.filter(trial_expires_at__gt=now, paid_until__isnull=True, google_paid_until__isnull=True, sponsored_until__isnull=True, ambassador_until__isnull=True, complimentary_until__isnull=True, complimentary_lifetime=False).count()
    attribution_by_kind = {}
    try:
        from .models import ReferralPolicyBindingM13
        attribution_by_kind = _group_counts(ReferralPolicyBindingM13.objects.all(), 'kind')
    except Exception:
        # Dashboard remains available during additive migration rollout; report the
        # unavailable section explicitly rather than silently fabricating zeroes.
        attribution_by_kind = {'_status': 'unavailable'}

    payload = {
        'schema_version': SCHEMA_VERSION,
        'generated_at': now.isoformat(),
        'stale_after_seconds': DEFAULT_STALE_SECONDS,
        'currency': 'NGN',
        'money_unit': 'kobo',
        'policy': policy_payload,
        'subscriptions': {
            'student_accounts': students.count(),
            'verified_payment_records': verified_payments.count(),
            'unverified_payment_records': payments.filter(verified=False).count(),
            'verified_recorded_gross_kobo': int(_sum(verified_payments, 'amount_ngn') * 100),
            'current_intro_price_ngn': int(config.monthly_intro_price_ngn),
            'current_monthly_price_ngn': int(config.monthly_price_ngn),
            'monthly_sales_enabled': bool(config.monthly_sales_enabled),
            'billing_frequency': 'monthly',
            'basis': 'Verified recorded payment amounts; not bank-settled net revenue.',
        },
        'ambassadors': {
            'applications_total': applications.count(),
            'applications_by_state': _group_counts(applications, 'state'),
            'appointments_total': appointments.count(),
            'appointments_by_state': _group_counts(appointments, 'state'),
            'appointments_by_role': _group_counts(appointments, 'role'),
            'active_service_now': len(active_service_rows),
            'service_expiring_30d': sum(1 for row in active_service_rows if row.service_until <= now + timedelta(days=30)),
        },
        'rewards': {
            'categories': ledger,
            'total_accrued_kobo': total_accrued,
            'total_reversed_kobo': total_reversed,
            'total_net_recorded_before_payout_allocation_kobo': total_net,
            'open_review_cases': RewardReviewCaseM14.objects.filter(state='open').count(),
            'evidence_processing_by_state': _group_counts(RewardEvidenceProcessingM14.objects.all(), 'state'),
            'evidence_capture_by_state': _group_counts(RewardEvidenceCaptureAttemptM13.objects.all(), 'state'),
            'settled_evidence_records': SettledPaymentEvidenceM13.objects.count(),
            'campus_batches': CampusRevenueBatchM14.objects.count(),
            'campus_pool_kobo': campus_pool,
            'campus_unallocated_kobo': campus_unallocated,
            'profit_closes_by_state': _group_counts(AnnualProfitShareCloseM14.objects.all(), 'state'),
            'profit_pool_kobo': profit_pool,
            'activation': reward_activations,
        },
        'referrals': {
            'student_invitation_codes': StudentReferralCode.objects.count(),
            'student_attributions': StudentReferralAttribution.objects.count(),
            'policy_bindings_by_kind': attribution_by_kind,
        },
        'entitlements': {
            'active_paid_until_accounts': active_paid,
            'active_google_paid_accounts': active_google,
            'active_sponsored_accounts': active_sponsored,
            'active_ambassador_accounts': active_ambassador,
            'active_complimentary_accounts': active_complimentary,
            'active_trial_accounts': active_trials,
            'new_monthly_sales_enabled': bool(config.monthly_sales_enabled),
        },
        'personal_commissions': {
            'records': commissions.count(),
            'by_state': personal_commission_states,
            'recorded_amount_kobo': _sum(commissions, 'amount_kobo'),
        },
        'withdrawals': {
            'records': withdrawals.count(),
            'by_state': withdrawal_states,
            'requested_or_approved_kobo': _sum(withdrawals.filter(state__in=('requested', 'approved')), 'amount_kobo'),
            'paid_kobo': _sum(withdrawals.filter(state='paid'), 'amount_kobo'),
        },
        'commercial': {
            'leads_total': leads.count(),
            'leads_by_state': _group_counts(leads, 'state'),
            'signed_agreements': agreements.count(),
            'settlements': settlements.count(),
            'refunds': refunds.count(),
            'commission_booked_kobo': _sum(settlements, 'commission_kobo'),
            'commission_reversed_kobo': _sum(refunds, 'commission_reversed_kobo'),
            'gross_collected_kobo': _sum(settlements, 'amount_kobo'),
            'tax_paid_kobo': _sum(settlements, 'tax_kobo'),
            'direct_costs_kobo': _sum(settlements, 'direct_cost_kobo'),
            'eligible_net_kobo': _sum(settlements, 'eligible_net_kobo'),
            'promotion_campaigns': promotions.count(),
            'promotion_redemptions_by_state': _group_counts(promotion_redemptions, 'state'),
            'promotion_budget_kobo': _sum(promotions, 'budget_kobo'),
            'promotion_reserved_kobo': _sum(promotions, 'reserved_kobo'),
            'promotion_spent_kobo': _sum(promotions, 'spent_kobo'),
            'provider_price_changes_by_state': _group_counts(provider_price_changes, 'state'),
            'provider_history_observations_by_state': _group_counts(provider_history_observations,'state'),
            'provider_history_scans_by_state': _group_counts(provider_history_scans,'state'),
            'posting_enabled': bool(getattr(settings, 'CW_M15_COMMERCIAL_POSTING_ENABLED', False)),
            'promotions_enabled': bool(getattr(settings, 'CW_M15_PROMOTIONS_ENABLED', False)),
        },
        'operations': {
            'workers': operation_rows,
            'workers_with_failures': sum(1 for row in operation_rows if row['failures'] > 0),
            'workers_with_active_lease': active_lease_count,
            'host_supervisors': host_agent_rows,
            'host_supervision_schema_available': host_supervision_schema_available,
            'host_supervisors_fresh': sum(1 for row in host_agent_rows if row['fresh']),
            'host_supervisors_stale': sum(1 for row in host_agent_rows if not row['fresh']),
        },
    }
    payload = _stringify_kobo(payload)
    payload['snapshot_sha256'] = snapshot_digest(payload)
    return payload


def student_snapshot(user, now=None):
    from .business_m09 import current, institution_eligible
    from .models import AmbassadorAppointmentM12, CampusBusinessSettings
    from .financial_core_m14 import activation_for, ledger_dashboard, wallet_reward_totals
    now = now or timezone.now()
    from .policy_runtime_m09 import prospective_display
    policy, config, displayed = prospective_display(_business_settings(),now)
    appointments = AmbassadorAppointmentM12.objects.filter(user=user).select_related('university')
    wallet = wallet_reward_totals(user)
    from .policy_invalidation_m09_r33 import programme_ready
    programmes = {
        name: programme_ready(name, now)
        for name in ('personal_ledger', 'achievement', 'campus', 'profit', 'unified_withdrawals')
    }
    payload = {
        'schema_version': SCHEMA_VERSION,
        'generated_at': now.isoformat(),
        'stale_after_seconds': DEFAULT_STALE_SECONDS,
        'policy_version': policy.pk if policy else None,
        'policy_sha256': snapshot_digest({'configuration': config}),
        'service': {
            'appointments': appointments.count(),
            'active_appointments': sum(1 for row in appointments if row.state == 'active' and row.service_until and row.service_until > now and institution_eligible(row)),
        },
        'subscription_pricing': {
            'intro_price_ngn': int(displayed.monthly_intro_price_ngn),
            'monthly_price_ngn': int(displayed.monthly_price_ngn),
            'new_sales_enabled': displayed.monthly_sales_enabled,
            'billing_frequency': 'monthly',
            'business_policy_version': policy.pk if policy else None,
            'feature_tiers': config.get('feature_tiers',{}),
            'registration_enabled': bool(config.get('registration_enabled',True)),
            'maintenance_mode': bool(config.get('maintenance_mode',False)),
            'basis': 'Effective prospective policy; actual local/provider checkout verification remains required.',
        },
        'financial_programmes': programmes,
        'wallet': wallet,
        'reward_ledger': ledger_dashboard(user),
    }
    payload['snapshot_sha256'] = snapshot_digest(payload)
    return payload


@transaction.atomic
def account_snapshot(user, now=None):
    """One account-scoped snapshot contract for referrals, withdrawals, subscriptions and entitlements.

    Read-only: never creates an invitation code, grants access, books money or initiates a payout.
    All sections share one generated_at, policy version and canonical digest.
    """
    from collections import defaultdict
    from .models import (StudentReferralCode, StudentReferralAttribution, StudentCommissionM01,
                         StudentWithdrawalM01, SubscriptionPayment)
    from .commerce_m01 import commission_status
    from .withdrawals_m01 import wallet as referral_wallet, enabled as withdrawals_enabled, valid_student
    from .personal_policy_m13 import public_terms
    from .subscription055i import status as subscription_status
    from .withdrawal_policy_m14 import active_minimum
    from cwic.access056 import decisions
    from cwic.collaboration import session_quota

    from .policy_invalidation_m09_r33 import revision
    from .models import StudentUser
    user=StudentUser.objects.select_for_update().filter(pk=user.pk,is_active=True,email_verified=True).first()
    if user is None:raise PermissionError("Account unavailable")
    policy_revision=revision()
    now = now or timezone.now()
    base = student_snapshot(user, now)
    config = _business_settings()
    subscription = subscription_status(user, config, now)
    subscription['payments'] = list(SubscriptionPayment.objects.filter(user=user).order_by('-pk').values(
        'plan', 'amount_ngn', 'verified', 'verified_at', 'service_starts_at', 'service_ends_at',
        'created_at', 'checkout_resolution')[:20])
    quota = session_quota(user, now)
    subscription['session_quota'] = quota
    subscription['dashboard_schema_version'] = SCHEMA_VERSION

    rows = StudentCommissionM01.objects.filter(referrer=user).select_related('receipt')
    totals = defaultdict(lambda: {'amount_kobo': 0, 'count': 0})
    for row in rows.iterator(chunk_size=250):
        item = totals[commission_status(row)]
        item['amount_kobo'] += int(row.amount_kobo)
        item['count'] += 1
    terms = public_terms(user)
    personal_wallet = referral_wallet(user)
    referral = {
        'code': StudentReferralCode.objects.filter(user=user).values_list('code', flat=True).first(),
        'invitation_count': StudentReferralAttribution.objects.filter(referrer=user).count(),
        'personal_terms': terms,
        'mode': getattr(settings, 'CW_STUDENT_CASH_REFERRALS', 'disabled'),
        'balances': [{'state': key, **value} for key, value in sorted(totals.items())],
        'wallet': personal_wallet,
        'withdrawals_enabled': bool(withdrawals_enabled() and valid_student(user) and not personal_wallet.get('new_policy_hold')),
    }

    request_rows = list(StudentWithdrawalM01.objects.filter(referrer=user).order_by('-pk').values(
        'id', 'state', 'amount_kobo', 'created_at', 'destination_bank', 'destination_last4',
        'minimum_kobo_at_request', 'minimum_activation_id')[:50])
    activation, minimum = active_minimum()
    withdrawal = {
        **personal_wallet,
        'enabled': bool(withdrawals_enabled() and valid_student(user) and not personal_wallet.get('new_policy_hold')),
        'requests': request_rows,
        'minimum_payout_kobo': int(minimum),
        'minimum_activation_id': activation.pk if activation else None,
    }

    from .remote_enforcement_m11_r36 import fresh_content_state
    entitlement = fresh_content_state(user,"account",rights=True)
    if entitlement is None:raise PermissionError("Account unavailable")
    if any(entitlement[k]!=subscription[k] for k in ("paid_access","academic_access","state","features","expires_at","paid_expires_at")):
        raise PolicySnapshotChanged("Entitlement changed during the snapshot")
    entitlement_payload = {
        'state': entitlement.get('state'),
        'features': entitlement.get('features', {}),
        'expires_at': entitlement.get('expires_at'),
        'offline_hours': subscription.get('offline_hours'),
        'session_quota': quota,
        'server_time': now.isoformat(),
    }

    payload = {
        **base,
        'account_id': str(user.pk),
        'policy_revision':policy_revision,
        'dashboard_contract': {
            'schema_version': SCHEMA_VERSION,
            'generated_at': now.isoformat(),
            'stale_after_seconds': DEFAULT_STALE_SECONDS,
            'currency': 'NGN',
            'money_unit': 'kobo',
            'policy_version': base.get('policy_version'),
        },
        'referrals': referral,
        'withdrawals': withdrawal,
        'subscription': subscription,
        'entitlements': entitlement_payload,
    }
    if policy_revision!=revision():
        # A concurrent owner publication invalidates this read; clients retry.
        raise PolicySnapshotChanged('Financial policy changed during the snapshot')
    payload = json_safe(payload)
    payload['snapshot_sha256'] = snapshot_digest(payload)
    return payload


@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def owner_dashboard_api(request):
    if not owner(request):
        return HttpResponseForbidden()
    from .business_views_m09 import fresh
    if not fresh(request):
        return HttpResponseForbidden('Fresh owner MFA required.')
    payload = owner_snapshot()
    response = JsonResponse(payload)
    response['Cache-Control'] = 'private, no-store, max-age=0'
    response['Pragma'] = 'no-cache'
    response['ETag'] = '"' + payload['snapshot_sha256'] + '"'
    return response


@never_cache
@staff_member_required(login_url='/admin/login/')
@require_GET
def owner_dashboard_page(request):
    if not owner(request):
        return HttpResponseForbidden()
    from .business_views_m09 import fresh
    if not fresh(request):
        return HttpResponseForbidden('Fresh owner MFA required.')
    return render(request, 'accounts/dashboard_sync_m16.html', {'snapshot': owner_snapshot()})


from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
@never_cache
def account_dashboard_api(request):
    if not request.user.is_active or not getattr(request.user, 'email_verified', False):
        return Response(status=403)
    try:payload = account_snapshot(request.user)
    except PolicySnapshotChanged:return Response({'detail':'Policy changed; refresh.'},status=409)
    except PermissionError:return Response(status=403)
    response = Response(payload)
    response['Cache-Control'] = 'private, no-store, max-age=0'
    response['Pragma'] = 'no-cache'
    response['ETag'] = '"' + payload['snapshot_sha256'] + '"'
    return response
