"""Version-bound prospective personal commissions using existing settlement wallet.
No provider writes, new bank transfers or general multi-programme ledger.
Legacy rows retain their original schedule. A local history cannot establish
independent provider completeness; ambiguous histories require review.
"""
from django.conf import settings
from django.db import transaction
from .models import (CampusBusinessSettings,PersonalPolicyActivationM13,ReferralPolicyBindingM13,
                     StudentCommissionM01,CommerceReceiptM01,SubscriptionPayment,GoogleOrderM01,
                     ReferralAttribution,StudentReferralAttribution,StudentUser)
from .business_m09 import current,owner,audit
from .business_rules_m09 import validate
from .personal_policy_rules_m13 import supported_policy,chronological_periods,amount_for
from .commerce_rules_m01 import reward_kobo,REWARDS


def available():
    return (not settings.DEBUG and getattr(settings,'CW_M13_PERSONAL_POLICY_ENABLED',False)
            and all(getattr(settings,k,False) for k in ('CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED'))
            and getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled') in ('all','plus'))


def latest():
    return PersonalPolicyActivationM13.objects.select_related('policy').order_by('-pk').first()


@transaction.atomic
def activate(actor,expected_policy,expected_activation,reason):
    owner(actor,lock=True)
    if not available():raise ValueError('Prospective personal policy activation unavailable')
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Reason required')
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    policy,p=current();old=latest()
    if not policy or policy.pk!=expected_policy or (old.pk if old else 0)!=expected_activation:raise ValueError('Policy changed; reload')
    supported_policy(p)
    if old and old.policy_id==policy.pk:return old
    row=PersonalPolicyActivationM13.objects.create(policy=policy,actor=actor,reason=reason.strip())
    audit('personal_policy_activated',{'activation':row.pk,'policy':policy.pk,'actor':str(actor.pk)})
    return row


def for_binding(kind,policy_id):
    if not available():return None
    if kind=='ambassador':
        return PersonalPolicyActivationM13.objects.select_related('policy').filter(policy_id=policy_id).order_by('-pk').first()
    return latest()


def config_for(binding):
    a=binding.personal_activation
    if not a or a.activated_at>binding.bound_at:raise ValueError('No prospective activation')
    config=supported_policy(a.policy.configuration)
    if validate(binding.configuration)!=config:raise ValueError('Binding configuration mismatch')
    if binding.kind=='ambassador' and (binding.policy_id!=a.policy_id or not binding.appointment_id or binding.appointment.user_id!=binding.attribution.referrer_id):raise ValueError('Ambassador binding mismatch')
    if binding.kind=='ordinary' and (binding.appointment_id or binding.policy_id):raise ValueError('Ordinary binding mismatch')
    return config


def history(binding):
    user_id=binding.attribution.user_id
    pay=list(SubscriptionPayment.objects.filter(user_id=user_id,verified=True).order_by('pk')[:1201])
    store=list(GoogleOrderM01.objects.filter(purchase__receipt__user_id=user_id,purchase__receipt__sandbox=False).order_by('pk')[:1201])
    if len(pay)+len(store)>1200:raise ValueError('Payment history exceeds supported bound')
    receipts={r.payment_id:r for r in CommerceReceiptM01.objects.filter(payment_id__in=[p.pk for p in pay],provider__in=('paystack','opay'),sandbox=False)}
    if any(p.plan!='monthly' or not p.verified_at or p.pk not in receipts or receipts[p.pk].user_id!=user_id or receipts[p.pk].amount_kobo!=p.amount_ngn*100 or receipts[p.pk].reference!=p.external_reference for p in pay):raise ValueError('Incomplete or unsupported Paystack history')
    if any(o.state not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED','PENDING_REFUND') for o in store):raise ValueError('Unresolved Google order history')
    from .payment_guard034 import is_opay_reference
    for p in pay:
        if (receipts[p.pk].provider=='opay')!=is_opay_reference(p.external_reference):
            raise ValueError('Historical commission provider identity conflict')
        if receipts[p.pk].provider=='opay':
            from .opay_live_m51a import require_live_evidence
            require_live_evidence(p)
    rows=[(receipts[p.pk].provider,p.pk,p.service_starts_at,p.service_ends_at,p.amount_ngn*100) for p in pay]
    rows += [('google',o.pk,o.service_start,o.service_end,o.amount_kobo) for o in store]
    return chronological_periods(rows,binding.bound_at)


def binding_for(user_id):
    return ReferralPolicyBindingM13.objects.filter(attribution__user_id=user_id,personal_activation__isnull=False).select_related('attribution','personal_activation__policy','appointment').first()


def source_key(receipt):
    if receipt.sandbox:raise ValueError('Sandbox receipt')
    if receipt.provider in ('paystack','opay') and receipt.payment_id:
        p=receipt.payment
        from .payment_guard034 import is_opay_reference
        if (receipt.provider=='opay')!=is_opay_reference(p.external_reference) or not p.verified_at:
            raise ValueError('Commission provider identity conflict')
        if receipt.provider=='opay':
            from .opay_live_m51a import require_live_evidence
            require_live_evidence(p)
        if p.user_id==receipt.user_id and p.verified and p.plan=='monthly' and p.amount_ngn*100==receipt.amount_kobo and p.external_reference==receipt.reference:return (receipt.provider,receipt.payment_id)
        raise ValueError('Paystack receipt mismatch')
    if receipt.provider=='google_order':
        o=GoogleOrderM01.objects.filter(order_id=receipt.reference,purchase__receipt__user_id=receipt.user_id,purchase__receipt__sandbox=False).first()
        if o and o.amount_kobo==receipt.amount_kobo:return ('google',o.pk)
    raise ValueError('Unknown receipt source')


@transaction.atomic
def accrue(binding,receipt):
    """Called only from existing verified live provider paths. Fail closed on ambiguity."""
    buyer_id=receipt.user_id
    StudentUser.objects.select_for_update().get(pk=buyer_id)
    binding=ReferralPolicyBindingM13.objects.select_for_update().get(pk=binding.pk)
    receipt=CommerceReceiptM01.objects.select_for_update().get(pk=receipt.pk)
    if receipt.user_id!=buyer_id or receipt.state!='verified' or receipt.user_id!=binding.attribution.user_id or binding.attribution.referrer_id==receipt.user_id or ReferralAttribution.objects.filter(user_id=receipt.user_id).exists():raise ValueError('Attribution conflict')
    config=config_for(binding);periods=history(binding);period=periods.get(source_key(receipt))
    if period is None:raise ValueError('Receipt not in chronological history')
    amount=amount_for(config,binding.kind,period)
    if amount>receipt.amount_kobo:
        raise ValueError('Frozen commission exceeds the exact provider-paid amount')
    prior=StudentCommissionM01.objects.filter(receipt__user_id=receipt.user_id).select_related('receipt')
    # Do not switch an old legacy record or rewrite a paid ordinal when delayed history appears.
    seen=set();replay=None
    for row in prior:
        if row.policy_binding_id!=binding.pk or row.referrer_id!=binding.attribution.referrer_id:raise ValueError('Prior commission policy conflict')
        if periods.get(source_key(row.receipt))!=row.period or amount_for(config,binding.kind,row.period)!=row.amount_kobo:raise ValueError('Prior commission chronology conflict')
        if row.period in seen:raise ValueError('Duplicate paid ordinal')
        seen.add(row.period)
        if row.receipt_id==receipt.pk:
            if row.period!=period or row.amount_kobo!=amount:raise ValueError('Prior commission amount conflict')
            replay=row
        elif row.period==period:raise ValueError('Duplicate paid ordinal')
    if replay is not None:return replay
    if not amount:return None
    return StudentCommissionM01.objects.create(receipt=receipt,referrer_id=binding.attribution.referrer_id,period=period,amount_kobo=amount,policy_binding=binding)


def owner_terms_at(at=None):
    from cwic.models import DomainEvent
    from .models import BusinessPolicyM09
    from .business_rules_m09 import defaults
    from django.utils import timezone
    at=at or timezone.now()
    event=DomainEvent.objects.filter(kind='business.owner_configuration_prospective_activation',created_at__lte=at).order_by('-pk').first()
    if event is None:return defaults()
    row=BusinessPolicyM09.objects.get(pk=event.payload['policy'],effective_at__lte=at)
    return validate(row.configuration)


def legacy_student_reward_allowed(attribution):
    """Only attribution created before its applicable prospective activation may
    use the M01 fixed schedule. Missing binding after activation is review-only.
    Existing signed ambassador terms stay version-bound, never ordinary fallback.
    """
    binding=ReferralPolicyBindingM13.objects.filter(attribution=attribution).first()
    if binding and binding.personal_activation_id:return False
    if binding and binding.kind=='ambassador':return False
    if binding and validate(binding.configuration)['ordinary_commissions']!=list(REWARDS):return False
    # Even missing bindings cannot silently substitute a legacy schedule for a
    # different policy that was effective when the attribution was created.
    policy=owner_terms_at(attribution.created_at)
    if policy['ordinary_commissions']!=list(REWARDS):return False
    return not PersonalPolicyActivationM13.objects.filter(activated_at__lte=attribution.created_at).exists()


def expected_amount(row,partner=False):
    """Shared integrity and wallet rule. Legacy rows are never repriced."""
    receipt=row.receipt
    if not row.policy_binding_id:
        # Historical booked rows remain frozen. New unbound rows cannot bypass
        # a prospective activation that predated the attribution.
        attribution=StudentReferralAttribution.objects.filter(user_id=receipt.user_id,referrer_id=row.referrer_id).first()
        if attribution and not legacy_student_reward_allowed(attribution):return 0
        if not attribution:return 0
        return reward_kobo(row.period,receipt.amount_kobo,live=not receipt.sandbox,eligible=True,partner=partner)
    if partner or receipt.sandbox:return 0
    try:
        b=row.policy_binding
        if b.attribution.user_id!=receipt.user_id or b.attribution.referrer_id!=row.referrer_id or receipt.user_id==row.referrer_id:return 0
        if history(b).get(source_key(receipt))!=row.period:return 0
        amount=amount_for(config_for(b),b.kind,row.period)
        return amount if amount<=receipt.amount_kobo else 0
    except ValueError:return 0


def public_terms(user):
    """Prospective terms only; previously bound referrals keep their own schedules."""
    from .models import AmbassadorAppointmentM12
    from .business_m09 import institution_eligible
    from django.utils import timezone
    a=AmbassadorAppointmentM12.objects.filter(user=user,state='active',service_until__gt=timezone.now()).select_related('policy','user').first()
    kind='ambassador' if a and a.policy_id and institution_eligible(a) else 'ordinary'
    activation=for_binding(kind,a.policy_id if kind=='ambassador' else None)
    if activation and kind=='ordinary':
        from .policy_invalidation_m09_r33 import assert_ordinary_binding_current
        try:assert_ordinary_binding_current(activation)
        except ValueError:activation=None
    if not activation:
        has_prior_activation=latest() is not None
        policy=owner_terms_at()
        review=kind=='ambassador' or has_prior_activation or policy['ordinary_commissions']!=list(REWARDS)
        return {'kind':kind,'activated_policy_version':None,'configured_schedule_kobo':[] if review else list(REWARDS),'retention_rewards':[],'maximum_kobo':0 if review else sum(REWARDS),'cash_mode':'disabled' if review else getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled'),'ambassador_activation_pending':kind=='ambassador','terms_scope':'review_required' if review else 'legacy_only'}
    p=supported_policy(activation.policy.configuration)
    return {'kind':kind,'activated_policy_version':activation.policy_id,'configured_schedule_kobo':p['ambassador_commissions' if kind=='ambassador' else 'ordinary_commissions'],'retention_rewards':p['retention_rewards'] if kind=='ambassador' else [],'maximum_kobo':sum(amount_for(p,kind,i) for i in range(1,121)),'cash_mode':getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled'),'ambassador_activation_pending':False}


@transaction.atomic
def accrue_legacy(receipt,referrer,period,amount):
    from .commerce_rules_m01 import legacy_commission_allowed
    buyer_id=receipt.user_id
    buyer=StudentUser.objects.select_for_update().get(pk=buyer_id)
    receipt=CommerceReceiptM01.objects.select_for_update().get(pk=receipt.pk)
    if receipt.user_id!=buyer_id or receipt.sandbox or receipt.state!='verified' or receipt.user_id==referrer.pk or buyer.has_complimentary_access:return None
    attribution=StudentReferralAttribution.objects.filter(user_id=receipt.user_id,referrer_id=referrer.pk).first()
    if not attribution or not legacy_student_reward_allowed(attribution) or ReferralAttribution.objects.filter(user_id=receipt.user_id).exists():return None
    from .paid_referrer_r64 import qualifying_referrer
    referrer=StudentUser.objects.get(pk=referrer.pk)
    if not qualifying_referrer(referrer,None,getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled')):return None
    provider,source=source_key(receipt)  # exact local provider/account/amount witness
    if provider in ('paystack','opay'):
        from cwic.models import PaymentReversal055k
        if PaymentReversal055k.objects.filter(payment_id=source).exists():return None
    elif not GoogleOrderM01.objects.filter(pk=source,state='PROCESSED',refund_kobo=0).exists():return None
    if reward_kobo(period,receipt.amount_kobo,live=True,eligible=True,partner=False)!=amount or amount<=0:return None
    rows=StudentCommissionM01.objects.filter(receipt__user_id=receipt.user_id).values_list(
        'receipt_id','referrer_id','period','amount_kobo','policy_binding_id')[:5]
    if not legacy_commission_allowed(rows,receipt.pk,referrer.pk,period,amount):
        audit('legacy_commission_cap_review',{'receipt':receipt.pk});return None
    row,_=StudentCommissionM01.objects.get_or_create(receipt=receipt,defaults={'referrer':referrer,'period':period,'amount_kobo':amount})
    return row
