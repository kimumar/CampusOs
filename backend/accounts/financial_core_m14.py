"""M13/M14 earned-reward ledger, achievement/campus accrual and profit close.

All values are integer kobo. Accruals and reversals are append-only and journaled.
This module never initiates a bank transfer or provider charge. New programmes are
owner-activated, prospective, and fail closed on incomplete settlement evidence.
"""
import hashlib
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Sum, Q, Count
from django.utils import timezone
from .models import (
    CampusBusinessSettings, BusinessPolicyM09, RewardProgrammeActivationM14,
    RewardLedgerEntryM14, RewardLedgerReversalM14, RewardWithdrawalAllocationM14,
    RewardReviewCaseM14, RewardEvidenceProcessingM14, AchievementSubscriberCreditM14,
    CampusRevenueBatchM14, AnnualProfitShareCloseM14, AnnualProfitShareAllocationM14,
    SettledPaymentEvidenceM13, ReferralPolicyBindingM13, StudentCommissionM01,
    CommerceReceiptM01, SubscriptionPayment, GoogleOrderM01, StudentWithdrawalM01,
    StudentRecoveryReceiptM01, RewardRecoveryM14, AmbassadorServicePeriodM12,
    AmbassadorAppointmentM12, StudentReferralAttribution,
    CommercialSettlementM15,
)
from cwic.models import (
    AcademicMembership, BankSettlement, BankStatementLine, BankMovement055m,
    PaymentReversal055k, FinanceClose, JournalEntry, JournalLine,
)
from cwic.services import post_journal, record_event
from .business_m09 import owner, current, audit
from .business_rules_m09 import validate
from .financial_core_rules_m14 import (
    campus_split, achievement_increment, cumulative_reversal, profit_pool,
    allocate_fifo, payout_journal_lines, allocate_recovery_fifo, add_months,
    reversal_receivable, profit_allocation_components, legacy_pool_period,
)

PROGRAMMES = {'achievement', 'campus', 'profit', 'personal_ledger', 'unified_withdrawals'}


def _security_gate():
    if settings.DEBUG or not all(getattr(settings, name, False) for name in ('CW_OWNER_MFA_REQUIRED', 'CW_TRUST_REQUIRED', 'CWIC_CANDIDATE_ENABLED')):
        raise ValueError('MFA, Trust and CWIC safeguards are required')

def _gate():
    if not getattr(settings, 'CW_M14_FINANCIAL_CORE_ENABLED', False):
        raise ValueError('M14 financial core is not enabled')
    _security_gate()


def _lock_business():
    CampusBusinessSettings.current()
    CampusBusinessSettings.objects.select_for_update().get(pk=1)


@transaction.atomic
def activate_programme(actor, programme, policy_id, expected_activation_id, enabled, reason, effective_at=None):
    owner(actor,lock=True); _gate(); _lock_business()
    if programme not in PROGRAMMES or type(enabled) is not bool:
        raise ValueError('Unknown programme or invalid state')
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 240:
        raise ValueError('Reason required')
    policy = BusinessPolicyM09.objects.select_for_update().get(pk=policy_id)
    latest = RewardProgrammeActivationM14.objects.filter(programme=programme).order_by('-effective_at','-pk').first()
    if (latest.pk if latest else 0) != expected_activation_id:
        raise ValueError('Programme activation changed; reload')
    now = timezone.now()
    when = effective_at or now
    if timezone.is_naive(when) or when < now:
        raise ValueError('Financial programme activation cannot be backdated')
    if policy.effective_at > when or validate(policy.configuration) != policy.configuration:
        raise ValueError('A validated effective policy is required')
    from .business_m09 import current
    effective,_=current(when)
    if enabled and (effective is None or effective.pk!=policy.pk):
        raise ValueError('New programme activation must use the effective policy revision')
    if enabled and programme in ('campus','profit') and not legacy_pool_period(when):
        raise ValueError('Legacy revenue and annual profit pools superseded by OWNER1; new university allocation is not activated')
    if enabled and programme == 'unified_withdrawals':
        if not getattr(settings, 'CW_STUDENT_WITHDRAWALS_ENABLED', False) or getattr(settings, 'CW_STUDENT_CASH_REFERRALS', 'disabled') not in ('all','plus'):
            raise ValueError('Existing withdrawal and cash-referral gates must already be enabled')
    row = RewardProgrammeActivationM14.objects.create(
        programme=programme, policy=policy, enabled=enabled, effective_at=when,
        actor=actor, reason=reason.strip())
    audit('reward_programme_activation', {'activation':row.pk,'programme':programme,'policy':policy.pk,'enabled':enabled,'actor':str(actor.pk)})
    return row


def activation_for(programme, at=None):
    at = at or timezone.now()
    if programme in ('campus', 'profit') and not legacy_pool_period(at):
        return None
    row = RewardProgrammeActivationM14.objects.filter(programme=programme, effective_at__lte=at, created_at__lte=at).select_related('policy').order_by('-effective_at','-pk').first()
    if not row or not row.enabled or row.policy.effective_at > at:
        return None
    return row


def _payable_account(category, appointment_id=None):
    if category == 'personal_commission' and not appointment_id:
        return 'student_referral_payable'
    return 'ambassador_payable'


def _journal_reference(prefix, source_key):
    return prefix + hashlib.sha256(source_key.encode()).hexdigest()


def _posting_date(occurred_at):
    lock = FinanceClose.objects.filter(pk=1).first()
    if lock and lock.closed_before and occurred_at < lock.closed_before:
        return timezone.now()
    return occurred_at


@transaction.atomic
def create_accrual(*, category, beneficiary, source_key, source_type, source_id, amount_kobo,
                   policy=None, appointment=None, university=None, occurred_at=None,
                   window_start=None, window_end=None, cash_eligible=False,
                   metadata=None, existing_journal=None):
    _lock_business()
    if category not in {x[0] for x in RewardLedgerEntryM14.CATEGORIES}:
        raise ValueError('Unknown reward category')
    if type(amount_kobo) is not int or amount_kobo <= 0 or type(source_id) is not int or source_id <= 0:
        raise ValueError('Positive integer amount and source required')
    if not isinstance(source_key, str) or not 1 <= len(source_key) <= 180:
        raise ValueError('Idempotency source key required')
    if type(cash_eligible) is not bool:
        raise ValueError('Explicit cash eligibility required')
    if metadata is not None and not isinstance(metadata, dict):
        raise ValueError('Metadata must be an object')
    account = _payable_account(category, appointment.pk if appointment else None)
    existing = RewardLedgerEntryM14.objects.select_for_update().filter(source_key=source_key).first()
    if existing:
        identity = (existing.category, existing.beneficiary_id, existing.amount_kobo, existing.source_type,
                    existing.source_id, existing.policy_id, existing.appointment_id, existing.university_id,
                    existing.window_start, existing.window_end, existing.metadata)
        expected = (category, beneficiary.pk, amount_kobo, source_type, source_id,
                    policy.pk if policy else None, appointment.pk if appointment else None,
                    university.pk if university else None, window_start, window_end, metadata or {})
        if identity != expected or (existing_journal is not None and existing.journal_entry_id!=existing_journal.pk):
            raise ValueError('Reward source already booked with different terms')
        return existing
    # A direct caller must not bypass the OWNER1 programme cutover. Existing
    # idempotent replays above remain valid; a historical liability may still
    # be recorded when its exact canonical source predates the supersession.
    if category == 'campus_revenue':
        if source_type != 'campus_settlement' or appointment is None or university is None or policy is None:
            raise ValueError('Canonical historical campus source required')
        batch=CampusRevenueBatchM14.objects.select_for_update().select_related('evidence').filter(evidence_id=source_id,policy=policy,university=university).first()
        if not batch or not legacy_pool_period(batch.evidence.bank_at) or occurred_at!=batch.evidence.bank_at:
            raise ValueError('Superseded campus pool or missing historical source')
        if (not batch.evidence.campus_attribution_verified or batch.evidence.university_id!=university.pk
                or appointment.university_id!=university.pk or appointment.user_id!=beneficiary.pk
                or source_key!=f'campus-evidence:{source_id}:appointment:{appointment.pk}'
                or not any(x.get('appointment_id')==appointment.pk and x.get('beneficiary_id')==str(beneficiary.pk) and x.get('amount_kobo')==amount_kobo for x in batch.allocations)):
            raise ValueError('Historical campus allocation identity mismatch')
    elif category == 'university_month_profit':
        from .university_profit_close_r349 import require_accrual
        require_accrual(beneficiary=beneficiary,source_key=source_key,source_type=source_type,source_id=source_id,
            amount_kobo=amount_kobo,policy=policy,appointment=appointment,university=university,
            window_start=window_start,window_end=window_end,metadata=metadata,cash_eligible=cash_eligible)
    elif category == 'annual_profit_share':
        if source_type != 'annual_profit_close' or appointment is None or university is None or policy is None:
            raise ValueError('Canonical historical profit close required')
        close=AnnualProfitShareCloseM14.objects.select_for_update().filter(pk=source_id,policy=policy,state='prepared').first()
        if (not close or not legacy_pool_period(close.period_end,end=True)
                or appointment.university_id!=university.pk or appointment.user_id!=beneficiary.pk
                or source_key!=f'profit-close:{source_id}:appointment:{appointment.pk}'
                or amount_kobo>close.pool_kobo):
            raise ValueError('Superseded annual pool or missing historical source')
        booked=RewardLedgerEntryM14.objects.filter(category=category,source_type=source_type,source_id=source_id).aggregate(n=Sum('amount_kobo'))['n'] or 0
        if booked+amount_kobo>close.pool_kobo:raise ValueError('Historical allocation exceeds closed pool')
    at = _posting_date(occurred_at or timezone.now())
    journal = existing_journal
    if journal is not None:
        journal=JournalEntry.objects.select_for_update().get(pk=journal.pk)
        if RewardLedgerEntryM14.objects.filter(journal_entry=journal).exists() or RewardLedgerReversalM14.objects.filter(journal_entry=journal).exists():
            raise ValueError('Existing journal is already assigned to a reward ledger record')
        debited=JournalLine.objects.filter(entry=journal,account='commission_expense').aggregate(n=Sum('debit_kobo'))['n'] or 0
        credited=JournalLine.objects.filter(entry=journal,account=account).aggregate(n=Sum('credit_kobo'))['n'] or 0
        if debited != amount_kobo or credited != amount_kobo:
            raise ValueError('Existing source journal does not support this reward liability')
    else:
        journal = post_journal(
            reference=_journal_reference('m14-accrual:', source_key), occurred_at=at,
            description=f'Accrued {category.replace("_", " ")} reward liability',
            lines=[('commission_expense', amount_kobo, 0), (account, 0, amount_kobo)])
    row = RewardLedgerEntryM14.objects.create(
        category=category, beneficiary=beneficiary, source_key=source_key, source_type=source_type,
        source_id=source_id, amount_kobo=amount_kobo, policy=policy, appointment=appointment,
        university=university, window_start=window_start, window_end=window_end,
        journal_entry=journal, cash_eligible=cash_eligible, metadata=metadata or {})
    record_event(key='m14-reward-accrual:'+hashlib.sha256(source_key.encode()).hexdigest(),
        kind='finance.reward_accrued_m14', payload={'entry':row.pk,'category':category,'beneficiary':str(beneficiary.pk),'amount_kobo':amount_kobo,'policy':policy.pk if policy else None})
    return row


def _entry_net(entry):
    reversed_amount = entry.reversals.aggregate(n=Sum('amount_kobo'))['n'] or 0
    return max(0, entry.amount_kobo - reversed_amount)


def _allocated(entry, states=('requested','approved','paid')):
    return RewardWithdrawalAllocationM14.objects.filter(entry=entry, withdrawal__state__in=states).aggregate(n=Sum('amount_kobo'))['n'] or 0

def ledger_paid_unrecovered(entry):
    """Net cash still retained by the beneficiary for this reward source."""
    allocations=list(RewardWithdrawalAllocationM14.objects.filter(entry=entry,withdrawal__state='paid').values('withdrawal_id','amount_kobo'))
    paid=sum(row['amount_kobo'] for row in allocations)
    ids=[row['withdrawal_id'] for row in allocations]
    recovered=0
    if ids:
        for recovery in RewardRecoveryM14.objects.filter(withdrawal_id__in=ids).only('allocations'):
            recovered += sum(item.get('amount_kobo',0) for item in recovery.allocations if item.get('entry_id')==entry.pk)
    return max(0,paid-recovered)


def reversal_receivable_amount(entry, amount_kobo):
    """Preview the exact receivable portion used by an append-only reversal."""
    return reversal_receivable(amount_kobo, _entry_net(entry), ledger_paid_unrecovered(entry))


def ledger_receivable_outstanding(entry):
    """Outstanding reversal receivable, net of exact bank-evidenced returns."""
    assigned=entry.reversals.aggregate(n=Sum('receivable_kobo'))['n'] or 0
    if not assigned:
        return 0
    withdrawal_ids=RewardWithdrawalAllocationM14.objects.filter(entry=entry).values_list('withdrawal_id',flat=True).distinct()
    recovered=0
    for recovery in RewardRecoveryM14.objects.filter(withdrawal_id__in=withdrawal_ids).only('allocations'):
        for item in recovery.allocations:
            if item.get('entry_id')==entry.pk and item.get('account')=='ambassador_receivable':
                amount=item.get('amount_kobo',0)
                if type(amount) is int and amount>0:
                    recovered+=amount
    return max(0,assigned-recovered)


@transaction.atomic
def reverse_accrual(entry, amount_kobo, source_key, reason, *, existing_journal=None):
    _lock_business()
    entry = RewardLedgerEntryM14.objects.select_for_update(of=('self',)).select_related('appointment').get(pk=entry.pk)
    if type(amount_kobo) is not int or amount_kobo <= 0 or not isinstance(reason,str) or not 1 <= len(reason.strip()) <= 240:
        raise ValueError('Positive reversal and reason required')
    if not isinstance(source_key,str) or not 1<=len(source_key)<=180:raise ValueError('Reversal source key required')
    old = RewardLedgerReversalM14.objects.select_for_update().filter(source_key=source_key).first()
    if old:
        if (old.entry_id != entry.pk or old.amount_kobo != amount_kobo or old.reason!=reason.strip()
                or (existing_journal is not None and old.journal_entry_id!=existing_journal.pk)):
            raise ValueError('Reversal idempotency conflict')
        return old
    if entry.category == 'university_month_profit':
        from .university_profit_close_r349 import require_correction
        require_correction(entry,amount_kobo,source_key,reason)
    prior = entry.reversals.aggregate(n=Sum('amount_kobo'))['n'] or 0
    if prior + amount_kobo > entry.amount_kobo:
        raise ValueError('Cumulative reversals exceed original accrual')
    allocations = list(RewardWithdrawalAllocationM14.objects.filter(entry=entry, withdrawal__state__in=['requested','approved','paid']).select_related('withdrawal'))
    reserved = sum(a.amount_kobo for a in allocations if a.withdrawal.state in ('requested','approved'))
    current_net = _entry_net(entry)
    if amount_kobo > current_net:
        raise ValueError('Reversal exceeds remaining liability')
    paid = ledger_paid_unrecovered(entry)
    if reserved:
        case, _ = RewardReviewCaseM14.objects.get_or_create(
            source_key='m14-review:'+hashlib.sha256((source_key+':reserved').encode()).hexdigest(),
            defaults={'beneficiary_id':entry.beneficiary_id,'entry':entry,'reason':'Refund/reversal conflicts with an open withdrawal reservation; owner review required.'})
        # Keep the liability reversal journaled; the open reservation is separately
        # blocked by the review case and cannot be paid until the owner resolves it.
    # Only the part that leaves paid cash above the new entitlement is a
    # receivable. Any unpaid part of the reward is reversed against payable.
    recovery = reversal_receivable(amount_kobo, current_net, paid)
    unpaid = amount_kobo - recovery
    lines = []
    if recovery:
        lines.append(('ambassador_receivable', recovery, 0))
    if unpaid:
        lines.append((_payable_account(entry.category, entry.appointment_id), unpaid, 0))
    lines.append(('commission_expense', 0, amount_kobo))
    if existing_journal is not None:
        existing_journal=JournalEntry.objects.select_for_update().get(pk=existing_journal.pk)
        if RewardLedgerEntryM14.objects.filter(journal_entry=existing_journal).exists() or RewardLedgerReversalM14.objects.filter(journal_entry=existing_journal).exists():
            raise ValueError('Existing journal is already assigned to a reward ledger record')
        expense_credit=JournalLine.objects.filter(entry=existing_journal,account='commission_expense').aggregate(n=Sum('credit_kobo'))['n'] or 0
        receivable_debit=JournalLine.objects.filter(entry=existing_journal,account='ambassador_receivable').aggregate(n=Sum('debit_kobo'))['n'] or 0
        payable_debit=JournalLine.objects.filter(entry=existing_journal,account=_payable_account(entry.category,entry.appointment_id)).aggregate(n=Sum('debit_kobo'))['n'] or 0
        if expense_credit != amount_kobo or receivable_debit != recovery or payable_debit != unpaid:
            raise ValueError('Existing refund journal does not support this reward reversal')
    journal = existing_journal or post_journal(
        reference=_journal_reference('m14-reversal:', source_key), occurred_at=_posting_date(timezone.now()),
        description='Reversed earned reward liability after verified refund', lines=lines)
    row = RewardLedgerReversalM14.objects.create(entry=entry, source_key=source_key,
        amount_kobo=amount_kobo, receivable_kobo=recovery, reason=reason.strip(),
        journal_entry=journal, recovery_required=bool(recovery))
    if recovery:
        RewardReviewCaseM14.objects.get_or_create(
            source_key='m14-review:'+hashlib.sha256((source_key+':paid').encode()).hexdigest(),
            defaults={'beneficiary_id':entry.beneficiary_id,'entry':entry,'reason':'Previously paid reward reversed; recovery receivable requires owner resolution.'})
    record_event(key='m14-reward-reversal:'+hashlib.sha256(source_key.encode()).hexdigest(),
        kind='finance.reward_reversed_m14',payload={'entry':entry.pk,'reversal':row.pk,
            'amount_kobo':amount_kobo,'receivable_kobo':recovery,'payable_reversal_kobo':unpaid,
            'recovery_required':bool(recovery)})
    return row


def _receipt_for_evidence(evidence):
    if evidence.provider in ('paystack','opay'):
        receipt = CommerceReceiptM01.objects.filter(provider=evidence.provider, payment_id=evidence.source_id,
            user_id=evidence.user_id, sandbox=False).select_related('payment','user').first()
    elif evidence.provider == 'google':
        order = GoogleOrderM01.objects.filter(pk=evidence.source_id).select_related('purchase__receipt').first()
        receipt = CommerceReceiptM01.objects.filter(provider='google_order', reference=order.order_id,
            user_id=evidence.user_id, sandbox=False).first() if order else None
    else:
        raise ValueError('Unknown evidence provider')
    if not receipt:
        raise ValueError('No exact non-sandbox commerce receipt')
    return receipt


def _verify_evidence(evidence, *, read_only=False):
    # Report-only inspection never takes settlement locks; all accrual callers retain locking.
    def evidence_rows(model):
        return model.objects.all() if read_only else model.objects.select_for_update()
    from .business_reconciliation_m17 import inspect_paystack, inspect_google
    if evidence.provider in ('paystack','opay'):
        from .settled_evidence_m13 import inspect_subscription
        report = inspect_subscription(evidence.provider,evidence.settlement_id,allow_payment_refunds=True)
        source = evidence_rows(SubscriptionPayment).get(pk=evidence.source_id)
        from .mixed_paystack_r72 import bank_evidence
        from cwic.models import BankSettlement
        bank = bank_evidence(BankSettlement.objects.get(pk=evidence.settlement_id))[0]
        identity = (source.user_id, source.amount_ngn*100, source.service_starts_at, source.service_ends_at)
    elif evidence.provider == 'google':
        from .google_itemised_settlement_r46 import has_itemised
        source=evidence_rows(GoogleOrderM01).get(pk=evidence.source_id)
        if has_itemised(source):
            from .google_itemised_rewards_r47 import verify
            return verify(evidence)
        report = inspect_google(evidence.settlement_id,allow_order_refunds=True,reporting_refunds=True)
        source = evidence_rows(GoogleOrderM01).select_related('purchase__receipt').get(pk=evidence.source_id)
        movement = evidence_rows(BankMovement055m).select_related('statement').get(pk=evidence.settlement_id)
        bank = movement.statement
        identity = (source.purchase.receipt.user_id, source.amount_kobo, source.service_start, source.service_end)
    else:
        raise ValueError('Unsupported settlement provider')
    from .evidence_rules_m13 import exact_batch_net
    exact_batch_net(evidence.provider,len(report['payments']),report['gross_kobo'],report['net_kobo'],itemised=report.get('allocation_basis')=='exact_provider_itemisation')
    report_id = evidence.source_id
    part = next((p for p in report['payments'] if p['id'] == report_id), None)
    if not part or (evidence.user_id,evidence.gross_kobo,evidence.service_start,evidence.service_end,evidence.net_kobo,evidence.bank_at) != (*identity,part['net_kobo'],bank.occurred_at):
        raise ValueError('Captured settlement evidence no longer matches provider and bank records')
    return source


def _refund_gross(evidence):
    if evidence.provider in ('paystack','opay'):
        if evidence.provider=='opay':
            from .opay_subscription_bank_m51a import inspect_reward_credit
            inspect_reward_credit(evidence.settlement_id,allow_payment_refunds=True)
        from .paystack_refund_evidence_r37 import verified_total
        return verified_total(SubscriptionPayment.objects.get(pk=evidence.source_id,user_id=evidence.user_id))
    if evidence.provider!='google':raise ValueError('Unknown evidence provider')
    order=GoogleOrderM01.objects.get(pk=evidence.source_id,purchase__receipt__user_id=evidence.user_id,purchase__receipt__sandbox=False)
    from .google_itemised_settlement_r46 import has_itemised
    if has_itemised(order):
        from .google_itemised_rewards_r47 import verify
        return verify(evidence).refund_kobo
    if order.refund_kobo:
        from .google_refund_evidence_r36 import verified_refund_allocation
        from .models import GoogleSettlementAllocationM01
        allocation=GoogleSettlementAllocationM01.objects.get(order=order,movement_id=evidence.settlement_id)
        if order.state not in ('REFUNDED','PARTIALLY_REFUNDED') or not verified_refund_allocation(order,allocation):raise ValueError('Verified final provider refund required')
    return order.refund_kobo


def _personal_entry_for_evidence(evidence):
    receipt = _receipt_for_evidence(evidence)
    commission = StudentCommissionM01.objects.select_for_update(of=('self',)).select_related(
        'policy_binding__personal_activation__policy','policy_binding__appointment','policy_binding__attribution').filter(receipt=receipt).first()
    if not commission or not commission.policy_binding_id:
        return None
    activation = activation_for('personal_ledger', evidence.bank_at)
    if not activation or evidence.bank_at < activation.effective_at:
        return None
    from .personal_policy_m13 import expected_amount
    if expected_amount(commission) != commission.amount_kobo or commission.amount_kobo <= 0:
        raise ValueError('Personal commission does not revalidate against its frozen referral policy')
    binding = commission.policy_binding
    if not binding.personal_activation_id or binding.personal_activation.activated_at > binding.bound_at:
        raise ValueError('Personal commission activation is not prospective')
    appointment = binding.appointment if binding.kind == 'ambassador' else None
    policy = binding.personal_activation.policy
    return create_accrual(category='personal_commission', beneficiary=commission.referrer,
        source_key=f'personal-commission:{commission.pk}', source_type='student_commission',
        source_id=commission.pk, amount_kobo=commission.amount_kobo, policy=policy,
        appointment=appointment, occurred_at=evidence.bank_at,
        cash_eligible=True, metadata={'evidence_id':evidence.pk,'provider':evidence.provider,'period':commission.period})


def _service_periods(university_id, at):
    return list(AmbassadorServicePeriodM12.objects.filter(
        appointment__university_id=university_id, starts_at__lte=at, expires_at__gt=at)
        .filter(Q(closed_at__isnull=True)|Q(closed_at__gt=at))
        .select_related('appointment','appointment__user').order_by('appointment__role','appointment_id')[:30])


@transaction.atomic
def accrue_campus_evidence(evidence_id):
    _lock_business()
    evidence = SettledPaymentEvidenceM13.objects.select_for_update().get(pk=evidence_id)
    if not evidence.campus_attribution_verified or not evidence.university_id or not evidence.membership_verified_at or evidence.membership_verified_at > evidence.bank_at:
        return None
    if not legacy_pool_period(evidence.bank_at):
        # Existing accruals and reversals are not removed. Future monthly net
        # profit must be reconciled independently; this is not a payout.
        return {'status':'owner1_monthly_pool_pending','historical_entries_preserved':True}
    activation = activation_for('campus', evidence.bank_at)
    if not activation:
        return None
    if evidence.bank_at < activation.effective_at:
        return None
    from .policy_invalidation_m09_r33 import assert_programme_current
    assert_programme_current(activation,'campus',evidence.bank_at)
    policy = validate(activation.policy.configuration)
    from .policy_invalidation_m09_r33 import programme_ready
    payout_activation = programme_ready('unified_withdrawals', evidence.bank_at)
    periods = _service_periods(evidence.university_id, evidence.bank_at)
    by_role = {}
    for period in periods:
        role = period.appointment.role
        if role in by_role:
            raise ValueError('Overlapping campus role service periods require roster review')
        by_role[role] = period.appointment
    split = campus_split(evidence.net_kobo, policy, tuple(by_role))
    batch, created = CampusRevenueBatchM14.objects.get_or_create(evidence=evidence, defaults={
        'university_id':evidence.university_id,'policy':activation.policy,'net_kobo':evidence.net_kobo,
        'pool_kobo':split['pool_kobo'],'unallocated_kobo':split['unallocated_kobo'],
        'allocations':[{'role':role,'appointment_id':by_role[role].pk,'beneficiary_id':str(by_role[role].user_id),'amount_kobo':amount}
                       for role,amount in split['allocations_kobo'].items()]})
    if not created and (batch.policy_id,batch.net_kobo,batch.pool_kobo,batch.unallocated_kobo)!=(activation.policy_id,evidence.net_kobo,split['pool_kobo'],split['unallocated_kobo']):
        raise ValueError('Campus batch already frozen with different policy or evidence')
    rows=[]
    for role, amount in split['allocations_kobo'].items():
        appointment = by_role[role]
        if amount <= 0:
            continue
        rows.append(create_accrual(category='campus_revenue',beneficiary=appointment.user,
            source_key=f'campus-evidence:{evidence.pk}:appointment:{appointment.pk}',
            source_type='campus_settlement',source_id=evidence.pk,amount_kobo=amount,
            policy=activation.policy,appointment=appointment,university=evidence.university,
            occurred_at=evidence.bank_at,cash_eligible=bool(payout_activation),
            metadata={'batch_id':batch.pk,'role':role,'net_kobo':evidence.net_kobo,'pool_kobo':split['pool_kobo']}))
    return {'batch_id':batch.pk,'pool_kobo':split['pool_kobo'],'allocations':len(rows),'unallocated_kobo':split['unallocated_kobo']}


def _programme_window(appointment, policy, at):
    if not appointment.activated_at or at < appointment.activated_at:
        return None
    months = policy['achievement_window_months']
    max_windows = policy['founding_years'] * 12 // months
    for index in range(max_windows):
        start = add_months(appointment.activated_at, index * months)
        end = add_months(start, months)
        if start <= at < end:
            return start, end
    return None


@transaction.atomic
def accrue_achievement_evidence(evidence_id):
    _lock_business()
    evidence = SettledPaymentEvidenceM13.objects.select_for_update().get(pk=evidence_id)
    # Any newly verified period can make a subscriber meet the frozen threshold.
    # The first surviving paid period anchors the original eligibility window.
    from .settled_evidence_m13 import complete_current_history
    from .financial_core_rules_m14 import qualifying_paid_periods
    chronology = complete_current_history(evidence.user_id,allow_refunds=True,reporting_refunds=True)
    captured = {(row.provider,row.source_id):row for row in SettledPaymentEvidenceM13.objects.filter(user_id=evidence.user_id)}
    valid_periods=qualifying_paid_periods(chronology,{key:_refund_gross(row) for key,row in captured.items()})
    if not valid_periods:return None
    first=valid_periods[0]
    first_evidence=captured[(first['provider'],first['source_id'])]
    activation = activation_for('achievement', first_evidence.bank_at)
    if not activation or first_evidence.bank_at < activation.effective_at:
        return None
    binding = ReferralPolicyBindingM13.objects.select_related('appointment','policy','attribution').filter(attribution__user_id=evidence.user_id,kind='ambassador').order_by('bound_at','pk').first()
    if not binding or binding.kind != 'ambassador' or not binding.appointment_id:
        return None
    appointment = AmbassadorAppointmentM12.objects.select_for_update().get(pk=binding.appointment_id)
    # Freeze the reward schedule to the first accepted subscriber credit in this
    # ambassador window. Later policy edits cannot reprice prior subscribers.
    prior_credits=list(AchievementSubscriberCreditM14.objects.select_for_update().filter(appointment=appointment,referred_user_id=evidence.user_id).order_by('pk')[:2])
    if len(prior_credits)>1:raise ValueError('Subscriber has multiple achievement credits; owner reconciliation required')
    start = None; end = None
    if prior_credits:
        prior_credit=prior_credits[0]
        start,end=prior_credit.window_start,prior_credit.window_end
        window_policy_obj=prior_credit.policy
        window_activation=prior_credit.activation
        # Original window and evidence remain immutable even if the first
        # retained period changes. Never credit the subscriber twice.
    else:
        for existing_credit in AchievementSubscriberCreditM14.objects.filter(appointment=appointment).select_related('policy','activation').order_by('created_at','pk'):
            candidate_window=(existing_credit.window_start,existing_credit.window_end)
            if candidate_window[0] <= first_evidence.bank_at < candidate_window[1]:
                start,end=candidate_window
                window_policy_obj=existing_credit.policy
                window_activation=existing_credit.activation
                break
    if start is None:
        from .policy_invalidation_m09_r33 import assert_programme_current
        assert_programme_current(activation,'achievement',first_evidence.bank_at)
        window_policy_obj=activation.policy
        window_activation=activation
        window_policy=validate(window_policy_obj.configuration)
        window=_programme_window(appointment,window_policy,first_evidence.bank_at)
        if not window:return None
        start,end=window
    policy=validate(window_policy_obj.configuration)
    if not AmbassadorServicePeriodM12.objects.filter(appointment=appointment,starts_at__lte=first_evidence.bank_at,expires_at__gt=first_evidence.bank_at).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=first_evidence.bank_at)).exists():
        return None
    from .policy_invalidation_m09_r33 import programme_ready
    from .financial_core_rules_m14 import achievement_window_periods
    qualified=achievement_window_periods(chronology,{key:_refund_gross(row) for key,row in captured.items()},start=start,end=end,required=policy['achievement_paid_periods'],bound_at=binding.bound_at)
    if not qualified:return None
    # Do not recognize a reward before the last required period was settled.
    qualified_at=max(p['bank_at'] for p in qualified)
    if not activation_for('achievement',qualified_at):return None
    if qualified_at >= end: return None
    if not AmbassadorServicePeriodM12.objects.filter(appointment=appointment,starts_at__lte=qualified_at,expires_at__gt=qualified_at).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=qualified_at)).exists():
        return None
    credit, created = AchievementSubscriberCreditM14.objects.get_or_create(
        appointment=appointment,referred_user_id=evidence.user_id,window_start=start,
        defaults={'evidence':first_evidence,'policy':window_policy_obj,'activation':window_activation,'window_end':end,'state':'valid'})
    if not created and (credit.window_end != end or credit.policy_id != window_policy_obj.pk or credit.activation_id != window_activation.pk):
        raise ValueError('Achievement subscriber already credited against a different frozen window policy')
    reinstated=False
    if not created and credit.state=='reversed':
        # Only exact requalification inside the original window is allowed.
        # Restored liability is held for separate owner release, and existing
        # payout recovery cases remain open. No new cash approval is inferred.
        if not prior_credits or credit.pk!=prior_credits[0].pk:
            raise ValueError('Frozen achievement credit identity mismatch')
        credit.state='valid';credit.reversed_at=None;credit.refund_checked_at=timezone.now()
        credit.save(update_fields=['state','reversed_at','refund_checked_at'])
        audit('achievement_credit_reinstated',{'credit':credit.pk,'appointment':appointment.pk,'subscriber':str(evidence.user_id),'original_evidence':credit.evidence_id,'qualifying_evidence':evidence.pk,'window_start':start.isoformat()})
        reinstated=True
    if credit.state != 'valid':raise ValueError('Unexpected achievement credit state')
    count = AchievementSubscriberCreditM14.objects.filter(appointment=appointment,window_start=start,window_end=end,state='valid').count()
    existing = list(RewardLedgerEntryM14.objects.select_for_update().filter(category='achievement_bonus',appointment=appointment,window_start=start).order_by('pk'))
    accrued = sum(_entry_net(row) for row in existing)
    result = achievement_increment(policy,count,accrued)
    if result['increment_kobo']:
        create_accrual(category='achievement_bonus',beneficiary=appointment.user,
            source_key='achievement:'+hashlib.sha256(f'{appointment.pk}:{start.isoformat()}:{result["target_kobo"]}:{evidence.pk}:{len(existing)}:{accrued}'.encode()).hexdigest(),
            source_type='achievement_window',source_id=appointment.pk,
            amount_kobo=result['increment_kobo'],policy=window_policy_obj,appointment=appointment,
            university=appointment.university,occurred_at=qualified_at,cash_eligible=not reinstated and programme_ready('unified_withdrawals',qualified_at),
            window_start=start,window_end=end,metadata={'subscriber_count':count,'target_kobo':result['target_kobo'],'activation_id':window_activation.pk,'qualifying_evidence_id':evidence.pk})
    return {'appointment_id':appointment.pk,'window_start':start.isoformat(),'qualifying_paid_subscribers':count,'target_kobo':result['target_kobo'],'increment_kobo':result['increment_kobo']}


@transaction.atomic
def process_evidence(evidence_id, retry_review=False):
    _gate(); _lock_business()
    evidence = SettledPaymentEvidenceM13.objects.select_for_update().get(pk=evidence_id)
    processing, _ = RewardEvidenceProcessingM14.objects.get_or_create(evidence=evidence)
    if processing.state == 'processed':
        return processing
    if processing.state == 'review' and not retry_review:
        return processing
    processing.attempts += 1;processing.last_attempt_at=timezone.now()
    details = {}; errors = []
    try:
        with transaction.atomic():
            _verify_evidence(evidence)
    except Exception as exc:
        processing.state='review';processing.reason='Settlement evidence revalidation failed';processing.details={'error_type':type(exc).__name__};processing.save(update_fields=['state','reason','details','attempts','last_attempt_at'])
        return processing
    for name, fn in (('personal',_personal_entry_for_evidence),('campus',accrue_campus_evidence),('achievement',accrue_achievement_evidence)):
        try:
            with transaction.atomic():
                result = fn(evidence.pk) if name != 'personal' else fn(evidence)
                if name=='personal' and isinstance(result,RewardLedgerEntryM14):
                    _reconcile_one_refund(result)
                if name=='campus':
                    for entry in RewardLedgerEntryM14.objects.filter(category='campus_revenue',source_id=evidence.pk).order_by('pk'):
                        _reconcile_one_refund(entry)
            if isinstance(result,RewardLedgerEntryM14):
                result={'entry_id':result.pk,'amount_kobo':result.amount_kobo}
            details[name] = result if result is not None else {'status':'not_activated_or_not_eligible'}
        except Exception as exc:
            errors.append(name)
            details[name] = {'status':'review_required','error_type':type(exc).__name__}
    # Refund reconciliation is a separate bounded worker. The settlement user
    # is the subscriber, not necessarily the reward beneficiary (referrer or
    # campus ambassador), so filtering this pass by evidence.user_id would
    # inspect the wrong ledger owner and could incorrectly mark this evidence
    # for review. The dedicated worker reconciles all eligible reward sources.
    processing.state = 'review' if errors else 'processed'
    processing.reason = ('One or more programme calculations require review' if errors else '')
    processing.details = details
    processing.processed_at = timezone.now() if not errors else None
    processing.save(update_fields=['state','reason','details','processed_at','attempts','last_attempt_at'])
    audit('settled_reward_evidence_processed',{'evidence':evidence.pk,'state':processing.state,'programmes':list(details)})
    return processing


def process_pending_evidence(limit=50):
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError('Invalid evidence batch size')
    from django.db.models import Exists, OuterRef
    existing = RewardEvidenceProcessingM14.objects.filter(evidence_id=OuterRef('pk'))
    new_limit=max(1,limit*4//5)
    new_ids=list(SettledPaymentEvidenceM13.objects.annotate(processed=Exists(existing)).filter(processed=False).order_by('pk').values_list('pk',flat=True)[:new_limit])
    retry_cutoff=timezone.now()-timedelta(minutes=15)
    retry_ids=list(RewardEvidenceProcessingM14.objects.filter(state='review',attempts__lt=5).filter(Q(last_attempt_at__isnull=True)|Q(last_attempt_at__lte=retry_cutoff)).order_by('last_attempt_at','pk').values_list('evidence_id',flat=True)[:max(0,limit-len(new_ids))])
    ids=list(dict.fromkeys(new_ids+retry_ids))
    processed = review = 0
    for pk in ids:
        from .worker_run056y import checkpoint
        checkpoint()
        row = process_evidence(pk,retry_review=True)
        processed += int(row.state == 'processed')
        review += int(row.state == 'review')
    return {'checked':len(ids),'processed':processed,'review':review,'money_moved':False}


def _refund_total_for_entry(entry):
    if entry.category == 'personal_commission':
        commission = StudentCommissionM01.objects.select_related('receipt__payment').get(pk=entry.source_id)
        receipt = commission.receipt
        if receipt.sandbox:raise ValueError('Sandbox receipt cannot fund reward reconciliation')
        if receipt.provider in ('paystack','opay'):
            evidence=SettledPaymentEvidenceM13.objects.get(provider=receipt.provider,source_id=receipt.payment_id,user_id=receipt.user_id)
            _verify_evidence(evidence)
            return receipt.amount_kobo, _refund_gross(evidence)
        if receipt.provider!='google_order' or receipt.sandbox:raise ValueError('Unsupported or sandbox reward receipt')
        order = GoogleOrderM01.objects.get(order_id=receipt.reference,purchase__receipt__user_id=receipt.user_id,purchase__receipt__sandbox=False)
        evidence=SettledPaymentEvidenceM13.objects.get(provider='google',source_id=order.pk,user_id=receipt.user_id)
        _verify_evidence(evidence)
        return receipt.amount_kobo, _refund_gross(evidence)
    if entry.category == 'campus_revenue':
        evidence = SettledPaymentEvidenceM13.objects.get(pk=entry.source_id)
        _verify_evidence(evidence)
        return evidence.gross_kobo, _refund_gross(evidence)
    return None, None


def _hold_reconciliation_review(entry, source_key, reason):
    entry=RewardLedgerEntryM14.objects.select_for_update().get(pk=entry.pk)
    case,created=RewardReviewCaseM14.objects.select_for_update().get_or_create(source_key=source_key,
        defaults={'beneficiary_id':entry.beneficiary_id,'entry':entry,'reason':reason})
    if not created and case.state!='open':
        case.state='open';case.reason=reason;case.resolution='';case.resolved_by=None;case.resolved_at=None
        case.save(update_fields=['state','reason','resolution','resolved_by','resolved_at'])
        audit('reward_review_case_reopened',{'case':case.pk,'entry':entry.pk})
    return case


def _reconcile_one_refund(row):
    row=RewardLedgerEntryM14.objects.select_for_update().get(pk=row.pk)
    gross,refunded=_refund_total_for_entry(row)
    if not gross or refunded is None or not 0<=refunded<=gross:raise ValueError('Invalid source refund evidence')
    prior=row.reversals.aggregate(n=Sum('amount_kobo'))['n'] or 0
    target=row.amount_kobo*refunded//gross
    delta=target-prior
    if delta<0:raise ValueError('Refund evidence regressed below booked reversal')
    if delta:
        return reverse_accrual(row,delta,f'refund:{row.pk}:{refunded}','Proportional reversal from verified provider refund')
    return None


@transaction.atomic
def reconcile_refunded_entries(limit=100, beneficiary_id=None, force=False):
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError('Invalid reconciliation batch')
    _lock_business()
    cutoff=timezone.now()-timedelta(minutes=15)
    query=RewardLedgerEntryM14.objects.filter(category__in=['personal_commission','campus_revenue'])
    if not force:query=query.filter(Q(last_reconciled_at__isnull=True)|Q(last_reconciled_at__lte=cutoff))
    if beneficiary_id is not None:query=query.filter(beneficiary_id=beneficiary_id)
    if query.count()>limit and beneficiary_id is not None:raise ValueError('Reward refund backlog exceeds the bounded withdrawal preflight; run the reconciliation worker first')
    rows = list(query.order_by('last_reconciled_at','pk')[:limit])
    reversed_count = review_count = 0
    for row in rows:
        try:
            with transaction.atomic():
                row=RewardLedgerEntryM14.objects.select_for_update().get(pk=row.pk)
                result=_reconcile_one_refund(row)
                reversed_count+=int(result is not None)
        except Exception:
            review_count += 1
            _hold_reconciliation_review(row,f'm14-review-reconcile:{row.pk}',
                'Reward refund reconciliation requires manual evidence review.')
        row.last_reconciled_at=timezone.now();row.save(update_fields=['last_reconciled_at'])
    # Revalidate every required paid period, not only the first receipt.
    credit_query=AchievementSubscriberCreditM14.objects.filter(state='valid')
    if beneficiary_id is not None:credit_query=credit_query.filter(appointment__user_id=beneficiary_id)
    if not force:credit_query=credit_query.filter(Q(refund_checked_at__isnull=True)|Q(refund_checked_at__lte=cutoff))
    if beneficiary_id is not None and credit_query.count()>limit:raise ValueError('Achievement refund backlog exceeds the bounded withdrawal preflight')
    credits = list(credit_query.select_related('evidence','appointment').order_by('refund_checked_at','pk')[:limit])
    for credit in credits:
        try:
            with transaction.atomic():
                credit=AchievementSubscriberCreditM14.objects.select_for_update().get(pk=credit.pk)
                if credit.state != 'valid':continue
                from .settled_evidence_m13 import complete_current_history
                from .financial_core_rules_m14 import achievement_window_periods
                binding=ReferralPolicyBindingM13.objects.get(attribution__user_id=credit.referred_user_id,appointment_id=credit.appointment_id,kind='ambassador')
                chronology=complete_current_history(credit.referred_user_id,allow_refunds=True,reporting_refunds=True)
                captured={(r.provider,r.source_id):r for r in SettledPaymentEvidenceM13.objects.filter(user_id=credit.referred_user_id)}
                policy=validate(credit.policy.configuration)
                qualified=achievement_window_periods(chronology,{key:_refund_gross(r) for key,r in captured.items()},start=credit.window_start,end=credit.window_end,required=policy['achievement_paid_periods'],bound_at=binding.bound_at)
                if qualified:
                    qualified_at=max(p['bank_at'] for p in qualified)
                    served=AmbassadorServicePeriodM12.objects.filter(appointment_id=credit.appointment_id,starts_at__lte=qualified_at,expires_at__gt=qualified_at).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=qualified_at)).exists()
                    if not served or not activation_for('achievement',qualified_at):
                        raise ValueError('Replacement qualification requires review of activation and service period')
                    credit.refund_checked_at=timezone.now();credit.save(update_fields=['refund_checked_at'])
                    continue
                credit.state='reversed';credit.reversed_at=timezone.now();credit.refund_checked_at=timezone.now();credit.save(update_fields=['state','reversed_at','refund_checked_at'])
                entries = list(RewardLedgerEntryM14.objects.filter(category='achievement_bonus',appointment=credit.appointment,window_start=credit.window_start).order_by('-created_at','-pk'))
                if not entries:
                    continue
                policy = validate(entries[0].policy.configuration) if entries[0].policy_id else None
                if policy is None:
                    raise ValueError('Achievement policy snapshot missing')
                count = AchievementSubscriberCreditM14.objects.filter(appointment=credit.appointment,window_start=credit.window_start,window_end=credit.window_end,state='valid').count()
                target = achievement_increment(policy,count,0)['target_kobo']
                outstanding = sum(_entry_net(e) for e in entries)
                excess = max(0,outstanding-target)
                for entry in entries:
                    if not excess:break
                    amount = min(excess,_entry_net(entry))
                    if amount:
                        result=reverse_accrual(entry,amount,f'achievement-refund:{credit.pk}:{entry.pk}:{entry.reversals.count()}',
                            'Verified retained paid periods no longer satisfy frozen achievement threshold')
                        if result is None:review_count+=1
                        else:reversed_count+=1
                        excess-=amount
        except Exception:
            review_count += 1
            credit.refund_checked_at=timezone.now();credit.save(update_fields=['refund_checked_at'])
            # Savepoint restores credit and every journal on a failed reversal.
            # Keep affected entries visibly held pending a successful retry.
            for entry in RewardLedgerEntryM14.objects.filter(category='achievement_bonus',
                    appointment=credit.appointment,window_start=credit.window_start):
                _hold_reconciliation_review(entry,f'm14-review-achievement:{credit.pk}:{entry.pk}',
                    'Achievement subscriber refund and milestone liability require manual reconciliation.')
    return {'checked':len(rows)+len(credits),'reversed':reversed_count,'review':review_count,'money_moved':False}


def wallet_reward_totals(user):
    """Return withdrawable and held earned rewards without erasing liabilities.

    Personal commissions mirror StudentCommissionM01 and are not double-counted.
    Non-personal entries need both an owner-published withdrawal activation and
    their own prospective cash_eligible release. Disabling payouts only moves
    existing amounts to held; it never deletes or rewrites the ledger.
    """
    rows = RewardLedgerEntryM14.objects.filter(beneficiary=user)
    held = 0; additional = 0; personal = 0; receivable = 0; policy_drift=False; commercial_hold=False
    from .policy_invalidation_m09_r33 import assert_programme_current
    try:
        unified = assert_programme_current(activation_for('unified_withdrawals'),'unified_withdrawals') is not None
    except ValueError:
        # Existing contractual balances remain visible and reserved amounts intact.
        unified = False; policy_drift=True
    for row in rows:
        amount = _entry_net(row)
        receivable += ledger_receivable_outstanding(row)
        if row.category == 'personal_commission':
            if row.cash_eligible: personal += amount
            continue
        if unified and row.cash_eligible:
            from django.core.exceptions import ObjectDoesNotExist
            try:
                if amount > _allocated(row): _commercial_withdrawal_guard(row)
            except (ValueError, ObjectDoesNotExist, KeyError, TypeError):
                commercial_hold=True
                committed=min(amount,_allocated(row))
                additional += committed; held += amount-committed
                continue
            additional += amount
        elif row.cash_eligible:
            # Disabling new unified withdrawals cannot strand an already reserved
            # or paid contractual liability. Only its unallocated remainder is held.
            committed=min(amount,_allocated(row))
            additional += committed
            held += amount-committed
        else:
            held += amount
    open_cases = RewardReviewCaseM14.objects.filter(beneficiary=user,state='open').count()
    return {'additional_qualified_kobo':additional,'held_reward_kobo':held,
            'personal_ledger_kobo':personal,'open_review_cases':open_cases,
            'withdrawal_hold':bool(open_cases or commercial_hold),'commercial_provider_hold':commercial_hold,'new_policy_hold':policy_drift,'recovery_receivable_kobo':receivable}


@transaction.atomic
def release_held_rewards(actor, entry_ids, reason):
    owner(actor,lock=True); _gate(); _lock_business()
    from .policy_invalidation_m09_r33 import assert_programme_current
    if not assert_programme_current(activation_for('unified_withdrawals'),'unified_withdrawals'):
        raise ValueError('Unified reward withdrawals must be prospectively activated first')
    if (not isinstance(entry_ids,list) or not 1 <= len(entry_ids) <= 500
            or any(type(x) is not int or x <= 0 for x in entry_ids) or len(set(entry_ids)) != len(entry_ids)):
        raise ValueError('Select a bounded unique set of positive reward entry IDs')
    if not isinstance(reason,str) or not 10 <= len(reason.strip()) <= 240:
        raise ValueError('Document the owner release reason')
    released=[]
    selected=list(RewardLedgerEntryM14.objects.select_for_update(of=('self',)).filter(pk__in=entry_ids).select_related('policy','appointment','university').order_by('pk'))
    if len(selected)!=len(entry_ids):raise ValueError('One or more selected reward entries do not exist')
    # Refresh provider refund state for the actual reward beneficiaries, not
    # the paying subscribers, before an owner can make held value withdrawable.
    for beneficiary_id in sorted({entry.beneficiary_id for entry in selected}):
        reconcile_refunded_entries(limit=500,beneficiary_id=beneficiary_id,force=True)
    for entry in selected:
        if entry.cash_eligible or entry.category == 'personal_commission':
            raise ValueError('Selected entry is already released or belongs to the personal legacy wallet')
        if _entry_net(entry) <= 0:
            raise ValueError('A fully reversed reward cannot be released')
        if RewardReviewCaseM14.objects.filter(entry=entry,state='open').exists():
            raise ValueError('Resolve the financial review case before releasing this liability')
        if entry.category == 'achievement_bonus':
            first_credit=AchievementSubscriberCreditM14.objects.filter(appointment=entry.appointment,window_start=entry.window_start).select_related('activation','evidence').order_by('created_at','pk').first()
            if not first_credit or first_credit.activation_id != entry.metadata.get('activation_id') or first_credit.policy_id != entry.policy_id:
                raise ValueError('Frozen achievement-window policy evidence is inconsistent')
            current_activation=activation_for('achievement',first_credit.evidence.bank_at)
            valid_count=AchievementSubscriberCreditM14.objects.filter(appointment=entry.appointment,window_start=entry.window_start,window_end=entry.window_end,state='valid').count()
            valid_entries=RewardLedgerEntryM14.objects.filter(category='achievement_bonus',appointment=entry.appointment,window_start=entry.window_start,window_end=entry.window_end)
            valid_net=sum(_entry_net(row) for row in valid_entries)
            target=achievement_increment(validate(entry.policy.configuration),valid_count,0)['target_kobo']
            if (not current_activation or current_activation.pk != first_credit.activation_id
                    or current_activation.policy_id != entry.policy_id or target <= 0 or valid_net > target):
                raise ValueError('Achievement programme was not active for the first paid subscriber in this window')
        elif entry.category == 'campus_revenue':
            evidence=SettledPaymentEvidenceM13.objects.get(pk=entry.source_id)
            batch=CampusRevenueBatchM14.objects.select_for_update().get(evidence=evidence)
            activation=activation_for('campus',evidence.bank_at)
            allocation=next((item for item in batch.allocations if item.get('appointment_id')==entry.appointment_id
                and item.get('beneficiary_id')==entry.beneficiary_id and item.get('amount_kobo')==entry.amount_kobo),None)
            served=AmbassadorServicePeriodM12.objects.filter(appointment_id=entry.appointment_id,
                starts_at__lte=evidence.bank_at,expires_at__gt=evidence.bank_at).filter(
                Q(closed_at__isnull=True)|Q(closed_at__gt=evidence.bank_at)).exists()
            if (not evidence.campus_attribution_verified or evidence.university_id!=entry.university_id
                    or batch.university_id!=entry.university_id or batch.policy_id!=entry.policy_id
                    or not activation or activation.policy_id!=entry.policy_id or not allocation or not served):
                raise ValueError('Campus attribution, frozen role allocation or service-period evidence is unavailable')
        elif entry.category == 'commercial_commission' and entry.source_type in ('m26a_campaign_commission','m26a_campaign_commission_recovery'):
            if not getattr(settings,'CW_M15_COMMERCIAL_POSTING_ENABLED',False):
                raise ValueError('Commercial financial posting is not enabled')
            _commercial_withdrawal_guard(entry)
        elif entry.category == 'commercial_commission':
            settlement=CommercialSettlementM15.objects.select_for_update(of=('self',)).select_related(
                'agreement__policy','agreement__lead__appointment','movement__statement').get(pk=entry.source_id)
            reversed_commission=settlement.refunds.aggregate(n=Sum('commission_reversed_kobo'))['n'] or 0
            from .commercial_advance_r66 import settlement_processing_fee,bound
            from .campaign_checkout_r66 import provider_hold
            fee=settlement_processing_fee(settlement);direct_cost=settlement.direct_cost_kobo-fee
            if settlement.zero_advance_id or not settlement.movement_id or settlement.movement.statement.signed_kobo<=0:raise ValueError('Non-bank offsets do not establish cash withdrawal eligibility')
            _commercial_withdrawal_guard(entry)
            campaign=bound(settlement.agreement_id)
            if campaign and provider_hold(campaign.payload['identity']):raise ValueError('Unresolved provider case blocks commission release')
            if (direct_cost<0 or not getattr(settings,'CW_M15_COMMERCIAL_POSTING_ENABLED',False)
                    or settlement.agreement.policy_id!=entry.policy_id
                    or settlement.agreement.lead.appointment_id!=entry.appointment_id
                    or settlement.agreement.lead.appointment.user_id!=entry.beneficiary_id
                    or settlement.commission_kobo!=entry.amount_kobo
                    or (not settlement.zero_advance_id and settlement.movement.kind not in ('campaign_batch_r67','commercial_advance_r66') and settlement.movement.statement.signed_kobo!=settlement.amount_kobo-fee)
                    or settlement.eligible_net_kobo!=settlement.amount_kobo-settlement.tax_kobo-settlement.direct_cost_kobo
                    or (settlement.tax_kobo and (not settlement.tax_movement_id or settlement.tax_movement.statement.signed_kobo!=-settlement.tax_kobo or not settlement.tax_movement.reviewed_by_id))
                    or (direct_cost and (not settlement.direct_cost_movement_id or settlement.direct_cost_movement.statement.signed_kobo!=-direct_cost or not settlement.direct_cost_movement.reviewed_by_id))
                    or _entry_net(entry)!=max(0,settlement.commission_kobo-reversed_commission)):
                raise ValueError('Commercial agreement, exact collection or refund allocation no longer matches the reward liability')
        elif entry.category == 'university_month_profit':
            from .university_profit_close_r349 import require_entry
            require_entry(entry)
        elif entry.category == 'annual_profit_share':
            close=AnnualProfitShareCloseM14.objects.get(pk=entry.source_id,state='allocated')
            allocation=AnnualProfitShareAllocationM14.objects.filter(close=close,ledger_entry=entry,
                appointment=entry.appointment,beneficiary=entry.beneficiary,amount_kobo=entry.amount_kobo).exists()
            activation=activation_for('profit',close.period_start)
            if not allocation or close.policy_id!=entry.policy_id or not activation or activation.policy_id!=close.policy_id:
                raise ValueError('Profit-sharing close, allocation or policy evidence is unavailable')
        entry.cash_eligible=True;entry.save(update_fields=['cash_eligible'])
        released.append(entry.pk)
    audit('reward_liabilities_released',{'entries':released,'reason':reason.strip(),'actor':str(actor.pk)})
    return {'released':released,'count':len(released)}


def _commercial_withdrawal_guard(entry):
    # Personal OPay ledger entries must not consume other qualified wallet
    # funds when their own provider proof or reversal is held. Validate again
    # at reservation and pre-transfer/confirmation via existing callers.
    if entry.category=='personal_commission':
        commission=StudentCommissionM01.objects.select_related('receipt__payment').filter(pk=entry.source_id,receipt__provider='opay').first()
        if commission is None and isinstance(entry.metadata,dict) and entry.metadata.get('provider')=='opay':
            raise ValueError('OPay reward ledger source unavailable')
        if commission is not None:
            from .personal_policy_m13 import expected_amount
            from .models import ReferralAttribution
            from .opay_reward_wallet_m51a import inspect_wallet_part
            from cwic.models import BankSettlementPayment
            if (entry.source_type!='student_commission' or entry.source_key!=f'personal-commission:{commission.pk}'
                    or entry.beneficiary_id!=commission.referrer_id or entry.amount_kobo!=commission.amount_kobo
                    or expected_amount(commission,partner=ReferralAttribution.objects.filter(user_id=commission.receipt.user_id).exists())!=commission.amount_kobo):raise ValueError('OPay reward ledger binding conflict')
            from django.core.exceptions import ObjectDoesNotExist
            try:
                match=BankSettlementPayment.objects.select_related('settlement').get(payment_id=commission.receipt.payment_id)
                amount,_=inspect_wallet_part(commission,match.settlement,timezone.now())
            except (ObjectDoesNotExist,KeyError,TypeError) as exc:
                raise ValueError('OPay reward settlement evidence unavailable') from exc
            if amount!=_entry_net(entry):raise ValueError('OPay reward ledger requires exact reversal reconciliation')
        return
    if entry.category=='university_month_profit':
        from .university_profit_close_r349 import require_entry
        return require_entry(entry)
    if entry.category!='commercial_commission':return
    if entry.source_type in ('m26a_campaign_commission','m26a_campaign_commission_recovery'):
        from .campaign_accounting_m27a import require_campaign_withdrawal
        return require_campaign_withdrawal(entry)
    from .commercial_advance_r66 import bound,settlement_processing_fee
    from .campaign_checkout_r66 import provider_hold
    s=CommercialSettlementM15.objects.select_related('agreement','movement').get(pk=entry.source_id)
    settlement_processing_fee(s)
    if s.zero_advance_id or not s.movement_id or s.movement.statement.signed_kobo<=0:raise ValueError('Non-bank offsets do not establish cash withdrawal eligibility')
    from .commercial_audit_r67 import agreement_state
    if (entry.source_type!='commercial_settlement' or entry.source_key!=f'commercial-settlement:{s.pk}'
            or entry.beneficiary_id!=s.agreement.lead.appointment.user_id or entry.appointment_id!=s.agreement.lead.appointment_id
            or entry.policy_id!=s.agreement.policy_id or entry.amount_kobo!=s.commission_kobo):
        raise ValueError('Commercial commission withdrawal binding conflict')
    agreement_state(s.agreement)
    c=bound(s.agreement_id)
    if c and provider_hold(c.payload['identity']):raise ValueError('Commercial provider case requires review before payout')


def _personal_withdrawal_guard(entry):
    if entry.category!='personal_commission':return
    # R347 retains sole authority for direct OPay. Other allocated personal
    # ledger entries must prove their own original captured provider settlement.
    if StudentCommissionM01.objects.filter(pk=entry.source_id,receipt__provider='opay').exists():
        return
    from django.core.exceptions import ObjectDoesNotExist
    from .personal_policy_m13 import expected_amount,source_key
    from .models import ReferralAttribution
    try:
        commission=StudentCommissionM01.objects.select_related('receipt__payment').get(pk=entry.source_id)
        receipt=commission.receipt
        source_key(receipt)
        if (receipt.provider not in ('paystack','google_order') or receipt.state!='verified'
                or entry.source_type!='student_commission' or entry.source_key!=f'personal-commission:{commission.pk}'
                or entry.beneficiary_id!=commission.referrer_id or receipt.user_id==commission.referrer_id
                or entry.amount_kobo!=commission.amount_kobo
                or expected_amount(commission,partner=ReferralAttribution.objects.filter(user_id=receipt.user_id).exists())!=commission.amount_kobo):
            raise ValueError('Personal reward ledger binding conflict')
        gross,refund=_refund_total_for_entry(entry)
        if not 0<=refund<=gross or gross<=0 or commission.amount_kobo-commission.amount_kobo*refund//gross!=_entry_net(entry):
            raise ValueError('Personal reward ledger requires exact reversal reconciliation')
    except (ObjectDoesNotExist,KeyError,TypeError) as exc:
        raise ValueError('Personal reward settlement evidence unavailable') from exc


@transaction.atomic
def allocate_withdrawal_sources(withdrawal):
    _lock_business()
    withdrawal = StudentWithdrawalM01.objects.select_for_update().get(pk=withdrawal.pk)
    if withdrawal.state != 'requested':
        raise ValueError('Only a new request can be source-allocated')
    if RewardReviewCaseM14.objects.filter(beneficiary=withdrawal.referrer,state='open').exists():
        raise ValueError('Open reward review blocks withdrawal')
    from .policy_invalidation_m09_r33 import assert_programme_current,assert_minimum_current
    assert_minimum_current(withdrawal.minimum_kobo_at_request)
    unified = assert_programme_current(activation_for('unified_withdrawals'),'unified_withdrawals') is not None
    allowed = ['personal_commission'] + (['achievement_bonus','campus_revenue','commercial_commission','annual_profit_share','university_month_profit'] if unified else [])
    rows = list(RewardLedgerEntryM14.objects.filter(beneficiary=withdrawal.referrer,category__in=allowed,cash_eligible=True).select_related('appointment').order_by('created_at','pk')[:1001])
    if len(rows)>1000:raise ValueError('Reward allocation exceeds safe bound')
    entries=[]
    for row in rows:
        used = _allocated(row)
        available = max(0,_entry_net(row)-used)
        if available:
            _commercial_withdrawal_guard(row)
            _personal_withdrawal_guard(row)
            entries.append({'id':row.pk,'available_kobo':available,'account':_payable_account(row.category,row.appointment_id)})
    plan=allocate_fifo(withdrawal.amount_kobo,entries)
    for item in plan['allocations']:
        RewardWithdrawalAllocationM14.objects.create(withdrawal=withdrawal,entry_id=item['id'],amount_kobo=item['amount_kobo'])
    if plan['allocated_kobo'] + plan['legacy_remainder_kobo'] != withdrawal.amount_kobo:
        raise ValueError('Withdrawal allocation did not reconcile')
    return plan


def verify_withdrawal_allocations(withdrawal):
    allocations=list(RewardWithdrawalAllocationM14.objects.filter(withdrawal=withdrawal).select_related('entry','entry__appointment')[:1001])
    if len(allocations)>1000:raise ValueError('Withdrawal allocation exceeds safe bound')
    allocated=sum(a.amount_kobo for a in allocations)
    if allocated>withdrawal.amount_kobo:
        raise ValueError('Reward allocations exceed withdrawal amount')
    for a in allocations:
        if a.entry.beneficiary_id!=withdrawal.referrer_id or not a.entry.cash_eligible or a.amount_kobo<=0:
            raise ValueError('Withdrawal allocation owner or eligibility conflict')
        _commercial_withdrawal_guard(a.entry)
        _personal_withdrawal_guard(a.entry)
        if a.amount_kobo > _entry_net(a.entry):
            raise ValueError('Reward liability was reversed after reservation; owner review required')
        total_allocated=_allocated(a.entry)
        if total_allocated > _entry_net(a.entry):
            raise ValueError('Reward liability is over-reserved')
    lines=payout_journal_lines(withdrawal.amount_kobo,[
        {'amount_kobo':a.amount_kobo,'account':_payable_account(a.entry.category,a.entry.appointment_id)} for a in allocations])
    return lines


@transaction.atomic
def record_reward_cash_return(actor, withdrawal_id, statement_id, evidence):
    owner(actor,lock=True); _security_gate()
    from .withdrawals_m01 import lock_wallet
    lock_wallet(StudentWithdrawalM01.objects.get(pk=withdrawal_id).referrer_id)
    line=BankStatementLine.objects.select_for_update().get(pk=statement_id)
    row=StudentWithdrawalM01.objects.select_for_update(of=('self',)).select_related('bank_movement__journal').get(pk=withdrawal_id)
    existing=RewardRecoveryM14.objects.filter(movement__statement_id=line.pk).select_related('movement').first()
    if existing:
        if existing.withdrawal_id!=row.pk or existing.movement.evidence_sha256!=evidence or existing.amount_kobo!=line.signed_kobo:
            raise ValueError('Returned bank credit replay conflicts with recorded evidence')
        return existing
    if row.state!='paid' or not row.bank_movement_id:
        raise ValueError('A confirmed paid withdrawal is required')
    prior_rows=list(RewardRecoveryM14.objects.select_for_update().filter(withdrawal=row).order_by('pk'))
    prior_total=sum(r.amount_kobo for r in prior_rows)
    remaining=row.amount_kobo-prior_total
    if remaining<=0 or line.signed_kobo<=0 or line.signed_kobo>remaining or line.occurred_at < row.bank_movement.statement.occurred_at:
        raise ValueError('Returned bank credit exceeds the outstanding recovery or predates payout')
    from cwic.finance053 import check
    from cwic.finance055k import source_evidence
    check(actor,line.bank_reference,line.occurred_at,evidence);source_evidence(evidence)
    from cwic.accounting055m import unmatched
    if not unmatched(BankStatementLine.objects.filter(pk=line.pk)).exists():
        raise ValueError('Returned bank credit is already allocated')
    allocations=list(RewardWithdrawalAllocationM14.objects.filter(withdrawal=row).select_related('entry','entry__appointment').order_by('created_at','pk'))
    prior_legacy=sum(r.legacy_kobo for r in prior_rows)
    recovered_by_entry={}
    for recovery in prior_rows:
        for item in recovery.allocations:
            ident=item.get('entry_id');amount=item.get('amount_kobo')
            if type(ident) is int and type(amount) is int:
                recovered_by_entry[ident]=recovered_by_entry.get(ident,0)+amount
    legacy_total=row.amount_kobo-sum(a.amount_kobo for a in allocations)
    entries=[]
    for allocation in reversed(allocations):
        available=max(0,allocation.amount_kobo-recovered_by_entry.get(allocation.entry_id,0))
        if available:
            # Clear an existing reversal receivable first. Any excess return
            # restores the legitimate unpaid payable for the same source.
            receivable=min(available,ledger_receivable_outstanding(allocation.entry))
            if receivable:
                entries.append({'id':allocation.entry_id,'available_kobo':receivable,'account':'ambassador_receivable'})
            payable=available-receivable
            if payable:
                entries.append({'id':allocation.entry_id,'available_kobo':payable,
                    'account':_payable_account(allocation.entry.category,allocation.entry.appointment_id)})
    plan=allocate_recovery_fifo(line.signed_kobo,max(0,legacy_total-prior_legacy),entries,legacy_first=False)
    journal_lines=[('bank',line.signed_kobo,0)]
    for item in plan['allocations']:
        journal_lines.append((item['account'],0,item['amount_kobo']))
    if plan['legacy_kobo']:
        journal_lines.append(('commission_expense',0,plan['legacy_kobo']))
    journal=post_journal(reference=f'm14-reward-return:{row.pk}:{line.pk}',occurred_at=line.occurred_at,
        description='Evidence-reviewed partial/full return of reward payout',lines=journal_lines)
    movement=BankMovement055m.objects.create(statement=line,journal=journal,kind='student_reward_return_m14',evidence_sha256=evidence,reviewed_by=actor)
    result=RewardRecoveryM14.objects.create(withdrawal=row,movement=movement,amount_kobo=line.signed_kobo,
        allocations=[{'entry_id':x['id'],'amount_kobo':x['amount_kobo'],'account':x['account']} for x in plan['allocations']],
        legacy_kobo=plan['legacy_kobo'])
    record_event(key=f'm14-reward-return:{row.pk}:{line.pk}',kind='finance.reward_cash_returned_m14',payload={'withdrawal':row.pk,'amount_kobo':line.signed_kobo,'movement':movement.pk,'remaining_recovery_kobo':remaining-line.signed_kobo})
    return result


@transaction.atomic
def prepare_profit_close(actor, start, end, reserve_kobo, evidence_sha256):
    owner(actor,lock=True); _gate(); _lock_business()
    if timezone.is_naive(start) or timezone.is_naive(end) or not start < end <= timezone.now():
        raise ValueError('Valid closed financial period required')
    if not legacy_pool_period(end,end=True):
        raise ValueError('Legacy annual profit close crosses OWNER1 supersession; reconciliation required')
    if type(reserve_kobo) is not int or reserve_kobo < 0:
        raise ValueError('Nonnegative reserve required')
    activation=activation_for('profit',start)
    if not activation:
        raise ValueError('Annual profit-sharing programme was not active at the start of this period')
    from .policy_invalidation_m09_r33 import assert_programme_current
    assert_programme_current(activation,'profit',start)
    close=FinanceClose.objects.filter(pk=1).first()
    if not close or not close.closed_before or close.closed_before < end:
        raise ValueError('The accounting period must be formally closed first')
    from cwic.finance054 import statements
    report=statements(start,end)
    period_summary = report['period']
    if (not report.get('consistent_database_snapshot') or report.get('statement_unmatched_count')
            or not period_summary.get('balanced') or period_summary.get('unclassified_accounts')):
        raise ValueError('Financial snapshot is inconsistent, unbalanced or has unmatched/unclassified entries')
    from cwic.finance055k import source_evidence
    from cwic.models import FinanceAttachment
    source_evidence(evidence_sha256)
    attachment=FinanceAttachment.objects.filter(sha256=evidence_sha256).first()
    if not attachment or attachment.uploaded_by_id != actor.pk:
        raise ValueError('Profit-close evidence must be independently uploaded by the approving owner')
    eligible_profit=report['income_statement']['surplus_kobo']
    calc=profit_pool(eligible_profit,reserve_kobo,validate(activation.policy.configuration)['annual_profit_share_bps'])
    row,created=AnnualProfitShareCloseM14.objects.get_or_create(period_start=start,period_end=end,defaults={
        'policy':activation.policy,'eligible_profit_kobo':eligible_profit,'reserve_kobo':reserve_kobo,
        'pool_kobo':calc['pool_kobo'],'state':'prepared','evidence_sha256':evidence_sha256,'prepared_by':actor})
    if not created and (row.policy_id,row.eligible_profit_kobo,row.reserve_kobo,row.pool_kobo,row.evidence_sha256)!=(activation.policy_id,eligible_profit,reserve_kobo,calc['pool_kobo'],evidence_sha256):
        raise ValueError('Profit close already prepared with different evidence or figures')
    return row


@transaction.atomic
def approve_profit_close(actor, close_id, allocations, reason, attested=False):
    from .policy_invalidation_m09_r33 import programme_ready
    owner(actor,lock=True); _gate(); _lock_business()
    if attested is not True or not isinstance(reason,str) or not 1 <= len(reason.strip()) <= 240:
        raise ValueError('Owner attestation and allocation reason required')
    row=AnnualProfitShareCloseM14.objects.select_for_update().select_related('policy').get(pk=close_id)
    if row.state not in ('prepared',):
        raise ValueError('Profit close is not awaiting allocation')
    if not legacy_pool_period(row.period_end,end=True):
        raise ValueError('Legacy annual profit close crosses OWNER1 supersession; reconciliation required')
    close=FinanceClose.objects.filter(pk=1).first()
    if not close or not close.closed_before or close.closed_before < row.period_end:
        raise ValueError('Financial period close changed')
    if not isinstance(allocations,list) or len(allocations) > 500 or (row.pool_kobo > 0 and not allocations) or (row.pool_kobo == 0 and allocations):
        raise ValueError('Explicit beneficiary allocations must match the approved pool')
    close_policy=validate(row.policy.configuration)
    split=profit_allocation_components(row.pool_kobo,close_policy,allocations)
    seen=set();total=0;prepared=[]
    for item in allocations:
        if not isinstance(item,dict) or set(item)!={'appointment_id','amount_kobo','individual_kobo','team_kobo'}:
            raise ValueError('Invalid profit allocation row')
        appointment_id=item['appointment_id'];amount=item['amount_kobo']
        if type(appointment_id) is not int or appointment_id<=0 or appointment_id in seen or type(amount) is not int or amount<=0:
            raise ValueError('Duplicate appointment or invalid amount')
        seen.add(appointment_id);total+=amount
        appointment=AmbassadorAppointmentM12.objects.select_for_update().select_related('user','university').get(pk=appointment_id)
        if appointment.cohort != 'lagos-founding':
            raise ValueError('Annual founding profit sharing is restricted to the founding cohort')
        if not appointment.activated_at or row.period_start >= add_months(appointment.activated_at,close_policy['founding_years']*12):
            raise ValueError('Founding profit-sharing service window has expired')
        served=AmbassadorServicePeriodM12.objects.filter(appointment=appointment,starts_at__lt=row.period_end,expires_at__gt=row.period_start).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=row.period_start)).exists()
        if not served:
            raise ValueError('Beneficiary did not serve during the closed financial period')
        prepared.append((appointment,amount,item['individual_kobo'],item['team_kobo']))
    if total != row.pool_kobo:
        raise ValueError('Beneficiary allocations must equal the configured profit pool exactly')
    journals=[]
    for appointment,amount,individual,team in prepared:
        entry=create_accrual(category='annual_profit_share',beneficiary=appointment.user,
            source_key=f'profit-close:{row.pk}:appointment:{appointment.pk}',source_type='annual_profit_close',
            source_id=row.pk,amount_kobo=amount,policy=row.policy,appointment=appointment,
            university=appointment.university,occurred_at=timezone.now(),cash_eligible=programme_ready('unified_withdrawals'),
            metadata={'close_id':row.pk,'period_start':row.period_start.isoformat(),'period_end':row.period_end.isoformat(),
                      'allocation_reason':reason.strip(),'individual_kobo':individual,'team_kobo':team})
        journals.append(entry.journal_entry)
        AnnualProfitShareAllocationM14.objects.create(close=row,appointment=appointment,beneficiary=appointment.user,
            amount_kobo=amount,ledger_entry=entry,allocated_by=actor,reason=reason.strip())
    # Each liability owns a separate balanced journal. The legacy singular close
    # reference is populated only when exactly one journal exists.
    row.state='allocated';row.approved_by=actor;row.approved_at=timezone.now();row.journal_entry=journals[0] if len(journals)==1 else None
    row.save(update_fields=['state','approved_by','approved_at','journal_entry'])
    audit('annual_profit_share_allocated',{'close':row.pk,'pool_kobo':row.pool_kobo,'beneficiaries':len(prepared),'individual_kobo':split['individual_kobo'],'team_kobo':split['team_kobo'],'actor':str(actor.pk)})
    return row


@transaction.atomic
def resolve_review_case(actor, case_id, resolution):
    owner(actor,lock=True); _security_gate(); _lock_business()
    if not isinstance(resolution,str) or not 10 <= len(resolution.strip()) <= 240:
        raise ValueError('Document the financial review resolution')
    entry_id=RewardReviewCaseM14.objects.values_list('entry_id',flat=True).get(pk=case_id,state='open')
    entry=RewardLedgerEntryM14.objects.select_for_update().get(pk=entry_id)
    case=RewardReviewCaseM14.objects.select_for_update(of=('self',)).select_related('entry').get(pk=case_id,state='open',entry_id=entry_id)
    if case.source_key.startswith('m14-review-reconcile:'):
        gross,refunded=_refund_total_for_entry(entry)
        if not gross or refunded is None or not 0<=refunded<=gross or entry.amount_kobo*refunded//gross != (entry.reversals.aggregate(n=Sum('amount_kobo'))['n'] or 0):
            raise ValueError('Resolve the underlying provider reversal before closing the review')
    if case.source_key.startswith('m14-review-achievement:'):
        # A narrative resolution must not release an over-accrued achievement.
        policy=validate(entry.policy.configuration)
        count=AchievementSubscriberCreditM14.objects.filter(appointment_id=entry.appointment_id,window_start=entry.window_start,window_end=entry.window_end,state='valid').count()
        total=sum(_entry_net(row) for row in RewardLedgerEntryM14.objects.filter(category='achievement_bonus',appointment_id=entry.appointment_id,window_start=entry.window_start))
        if total>achievement_increment(policy,count,0)['target_kobo']:
            raise ValueError('Achievement liability remains over-accrued')
        # Recheck current exact frozen-window qualification. A valid credit
        # can remain valid after partial refunds; a narrative alone is insufficient.
        ident=case.source_key.split(':')[1]
        credit=AchievementSubscriberCreditM14.objects.get(pk=int(ident),appointment_id=entry.appointment_id,window_start=entry.window_start)
        from .settled_evidence_m13 import complete_current_history
        from .financial_core_rules_m14 import achievement_window_periods
        binding=ReferralPolicyBindingM13.objects.get(attribution__user_id=credit.referred_user_id,appointment_id=credit.appointment_id,kind='ambassador')
        history=complete_current_history(credit.referred_user_id,allow_refunds=True,reporting_refunds=True)
        captured={(r.provider,r.source_id):r for r in SettledPaymentEvidenceM13.objects.filter(user_id=credit.referred_user_id)}
        qualified=achievement_window_periods(history,{key:_refund_gross(r) for key,r in captured.items()},start=credit.window_start,end=credit.window_end,required=validate(credit.policy.configuration)['achievement_paid_periods'],bound_at=binding.bound_at)
        if bool(qualified)!=(credit.state=='valid'):
            raise ValueError('Achievement credit reconciliation remains unresolved')
        if qualified:
            at=max(p['bank_at'] for p in qualified)
            if not activation_for('achievement',at) or not AmbassadorServicePeriodM12.objects.filter(appointment_id=credit.appointment_id,starts_at__lte=at,expires_at__gt=at).filter(Q(closed_at__isnull=True)|Q(closed_at__gt=at)).exists():
                raise ValueError('Achievement qualification service or activation remains unresolved')
    allocations=list(RewardWithdrawalAllocationM14.objects.filter(entry=case.entry).select_related('withdrawal'))
    if any(a.withdrawal.state in ('requested','approved') for a in allocations):
        raise ValueError('Cancel or complete all open withdrawals before resolving this case')
    paid_by_withdrawal={}
    for allocation in allocations:
        if allocation.withdrawal.state=='paid':
            paid_by_withdrawal[allocation.withdrawal_id]=paid_by_withdrawal.get(allocation.withdrawal_id,0)+allocation.amount_kobo
    recovered_by_entry=0
    for recovery in RewardRecoveryM14.objects.filter(withdrawal_id__in=paid_by_withdrawal):
        recovered_by_entry += sum(item.get('amount_kobo',0) for item in recovery.allocations
            if item.get('entry_id')==case.entry_id and item.get('account')=='ambassador_receivable')
    receivable_required=case.entry.reversals.aggregate(n=Sum('receivable_kobo'))['n'] or 0
    if recovered_by_entry < receivable_required:
        raise ValueError('The exact reversal receivable must be fully recovered before resolving this case')
    case.state='resolved';case.resolution=resolution.strip();case.resolved_by=actor;case.resolved_at=timezone.now()
    case.save(update_fields=['state','resolution','resolved_by','resolved_at'])
    audit('reward_review_case_resolved',{'case':case.pk,'actor':str(actor.pk)})
    return case


def ledger_dashboard(user=None):
    output={}
    for category,_ in RewardLedgerEntryM14.CATEGORIES:
        rows=RewardLedgerEntryM14.objects.filter(category=category)
        reversals=RewardLedgerReversalM14.objects.filter(entry__category=category)
        if user is not None:
            rows=rows.filter(beneficiary=user)
            reversals=reversals.filter(entry__beneficiary=user)
        totals=rows.aggregate(n=Sum('amount_kobo'),count=Count('pk'))
        reversed_total=reversals.aggregate(n=Sum('amount_kobo'))['n'] or 0
        receivable_assigned=reversals.aggregate(n=Sum('receivable_kobo'))['n'] or 0
        entry_ids=set(rows.values_list('pk',flat=True))
        receivable_recovered=0
        if entry_ids:
            withdrawal_ids=RewardWithdrawalAllocationM14.objects.filter(entry_id__in=entry_ids).values_list('withdrawal_id',flat=True).distinct()
            for recovery in RewardRecoveryM14.objects.filter(withdrawal_id__in=withdrawal_ids).only('allocations'):
                for item in recovery.allocations:
                    if item.get('entry_id') in entry_ids and item.get('account')=='ambassador_receivable':
                        amount=item.get('amount_kobo',0)
                        if type(amount) is int and amount>0:
                            receivable_recovered+=amount
        accrued=totals['n'] or 0
        output[category]={'entries':totals['count'] or 0,'accrued_kobo':accrued,
                          'reversed_kobo':reversed_total,'net_kobo':accrued-reversed_total,
                          'receivable_assigned_kobo':receivable_assigned,
                          'receivable_recovered_kobo':receivable_recovered,
                          'receivable_outstanding_kobo':max(0,receivable_assigned-receivable_recovered)}
    return output


def audit_withdrawal_invariants(limit=10000):
    """Read-only whole-wallet/withdrawal reconciliation; never changes balances or pays."""
    if type(limit) is not int or not 1<=limit<=50000:raise ValueError('Invalid financial audit bound')
    entries=list(RewardLedgerEntryM14.objects.order_by('pk')[:limit])
    if len(entries)>=limit and RewardLedgerEntryM14.objects.count()>limit:raise ValueError('Ledger exceeds bounded audit window; run partitioned review')
    entry_issues=[];entry_count=0
    journal_counts={}
    for entry in entries:
        if entry.journal_entry_id:journal_counts[entry.journal_entry_id]=journal_counts.get(entry.journal_entry_id,0)+1
    reversals=list(RewardLedgerReversalM14.objects.order_by('pk').values('pk','journal_entry_id')[:limit+1])
    if len(reversals)>limit:raise ValueError('Reversal history exceeds bounded audit window')
    for reversal in reversals:
        if reversal['journal_entry_id']:journal_counts[reversal['journal_entry_id']]=journal_counts.get(reversal['journal_entry_id'],0)+1
    for entry in entries:
        entry_count+=1
        if not entry.journal_entry_id or journal_counts.get(entry.journal_entry_id)!=1:
            entry_issues.append({'entry_id':entry.pk,'issue':'missing_or_shared_reward_journal'})
        reversed_total=entry.reversals.aggregate(n=Sum('amount_kobo'))['n'] or 0
        receivable_total=entry.reversals.aggregate(n=Sum('receivable_kobo'))['n'] or 0
        active_allocated=RewardWithdrawalAllocationM14.objects.filter(entry=entry,withdrawal__state__in=('requested','approved')).aggregate(n=Sum('amount_kobo'))['n'] or 0
        net=max(0,entry.amount_kobo-reversed_total)
        paid_unrecovered=ledger_paid_unrecovered(entry)
        receivable_outstanding=ledger_receivable_outstanding(entry)
        if reversed_total>entry.amount_kobo or receivable_total>reversed_total or active_allocated+max(0,paid_unrecovered-receivable_outstanding)>net or paid_unrecovered>net+receivable_outstanding:
            entry_issues.append({'entry_id':entry.pk,'reversed_kobo':reversed_total,'receivable_kobo':receivable_total,'active_allocated_kobo':active_allocated,'paid_unrecovered_kobo':paid_unrecovered,'receivable_outstanding_kobo':receivable_outstanding,'net_kobo':net})
    for reversal in reversals:
        if not reversal['journal_entry_id'] or journal_counts.get(reversal['journal_entry_id'])!=1:
            entry_issues.append({'reversal_id':reversal['pk'],'issue':'missing_or_shared_reversal_journal'})
    withdrawals=list(StudentWithdrawalM01.objects.order_by('pk')[:limit])
    if len(withdrawals)>=limit and StudentWithdrawalM01.objects.count()>limit:raise ValueError('Withdrawal history exceeds bounded audit window; run partitioned review')
    withdrawal_issues=[]
    for withdrawal in withdrawals:
        allocations=list(RewardWithdrawalAllocationM14.objects.filter(withdrawal=withdrawal))
        allocated=sum(row.amount_kobo for row in allocations)
        if allocated>withdrawal.amount_kobo or (withdrawal.state=='paid' and not withdrawal.bank_movement_id) or (withdrawal.state!='paid' and withdrawal.bank_movement_id):
            withdrawal_issues.append({'withdrawal_id':withdrawal.pk,'state':withdrawal.state,'amount_kobo':withdrawal.amount_kobo,'allocated_kobo':allocated,'bank_movement_id':withdrawal.bank_movement_id})
        if withdrawal.state=='paid' and withdrawal.bank_movement_id:
            movement=withdrawal.bank_movement
            totals=JournalLine.objects.filter(entry=movement.journal).aggregate(debit=Sum('debit_kobo'),credit=Sum('credit_kobo'))
            debit=int(totals['debit'] or 0);credit=int(totals['credit'] or 0)
            if movement.statement.signed_kobo!=-withdrawal.amount_kobo or debit!=credit or debit!=withdrawal.amount_kobo:
                withdrawal_issues.append({'withdrawal_id':withdrawal.pk,'issue':'paid_payout_bank_or_journal_mismatch','statement_kobo':movement.statement.signed_kobo,'debit_kobo':debit,'credit_kobo':credit})
        for allocation in allocations:
            if allocation.entry.beneficiary_id!=withdrawal.referrer_id or allocation.amount_kobo<=0:
                withdrawal_issues.append({'withdrawal_id':withdrawal.pk,'entry_id':allocation.entry_id,'issue':'allocation_owner_or_amount_conflict'})
            if withdrawal.state in ('requested','approved') and allocation.amount_kobo>_entry_net(allocation.entry):
                withdrawal_issues.append({'withdrawal_id':withdrawal.pk,'entry_id':allocation.entry_id,'issue':'active_allocation_exceeds_net_liability'})
            elif withdrawal.state=='paid':
                paid_unrecovered=ledger_paid_unrecovered(allocation.entry)
                net_plus_receivable=_entry_net(allocation.entry)+ledger_receivable_outstanding(allocation.entry)
                if paid_unrecovered>net_plus_receivable:
                    withdrawal_issues.append({'withdrawal_id':withdrawal.pk,'entry_id':allocation.entry_id,'issue':'paid_reward_receivable_mismatch'})
    return {'entries_checked':entry_count,'withdrawals_checked':len(withdrawals),
            'entry_issues':entry_issues[:100],'withdrawal_issues':withdrawal_issues[:100],
            'passed':not entry_issues and not withdrawal_issues,'money_moved':False}
