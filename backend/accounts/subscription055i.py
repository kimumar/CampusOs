"""Read-only status and explicitly authorized prospective policy updates."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError
from urllib.parse import urlsplit
from cwic.subscription_rules055i import APPROVED,validate_policy,offline_hours
from cwic.access056 import decisions
from .plan_rules056 import catalogue, availability
from .commercial_m01 import intro_eligible, pending_intro, pending_checkout
from .models import CampusBusinessSettings,SubscriptionPolicyRevision

def values(config):return {k:getattr(config,k) for k in APPROVED}

def billing_url(user, *, opay_available=False, paystack_available=True):
    from .payment_control_r176 import allows
    if not allows('website'):return None
    # Store distribution is never allowed to advertise external checkout.
    if getattr(settings,'CW_TRUST_DISTRIBUTION','store')=='store':return None
    if not getattr(settings,'CW_SUBSCRIPTION_EXTERNAL_CHECKOUT',False) or not user.has_usable_password():return None
    from .paystack_service import checkout_configured
    paystack_ready=paystack_available and allows('paystack') and bool(getattr(settings,'PAYSTACK_SECRET_KEY','')) and checkout_configured()
    if not (paystack_ready or opay_available):return None
    base=getattr(settings,'CAMPUS_WALK_PUBLIC_URL','')
    try:
        u=urlsplit(base)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment or u.path not in ('','/') or u.port not in (None,443):return None
        return base.rstrip('/')+'/billing/'
    except (ValueError,TypeError):return None

@transaction.atomic
def status(user,config,now=None):
    # Serialize the published grant/version against existing payment, refund and
    # entitlement mutations. Never label a stale request.user with a new version.
    user=user.__class__.objects.select_for_update().get(pk=user.pk)
    now=timezone.now() if now is None else now
    result=decisions(user,now)
    from cwic.generation_entitlement_r99 import eligible
    result['advanced_generation_eligible']=bool(result['paid_access'] and result['features'].get('academics') and eligible(user,now))
    current=values(config)
    from .policy_runtime_m09 import prospective_display
    business_version,business,display=prospective_display(config,now)
    current=values(display)
    from .provider_prices_m10 import checkout_allowed
    provider_checkout={name:checkout_allowed(name,policy_snapshot=(business_version,business),local=config) for name in ('google','paystack')}
    hours=offline_hours(business['offline_hours'],signed=bool(getattr(settings,'CW_TRUST_ENABLED',False) and result['paid_access']))
    if getattr(settings,'CW_TRUST_ENABLED',False) and getattr(settings,'CW_TRUST_DISTRIBUTION','store')=='compat-online':hours=0
    revision=SubscriptionPolicyRevision.objects.order_by('-pk').first()
    eligible=intro_eligible(user,policy=business)
    # Read only the existing direct-OPay release and merchant gates. A disabled
    # Paystack choice must not hide the shared website billing entry point.
    from .opay_live_m51a import available as opay_available
    from .paystack_live_m01 import configured as recurring_configured
    amount=(display.monthly_intro_price_ngn if eligible else display.monthly_price_ngn)*100
    provider_checkout['opay']=bool(not result['paid_access'] and opay_available(user,amount))
    # The OPay availability predicate independently checks canonical pricing,
    # new-sales policy, merchant evidence and the direct gateway switch.
    if provider_checkout['opay']:
        display.monthly_sales_enabled=True
    recurring_available=bool(provider_checkout['paystack'] and recurring_configured())
    result.update({'free_local_access':result['features']['account'], 'intro_eligible':eligible, 'intro_checkout_pending':eligible and pending_intro(user), 'checkout_pending':pending_checkout(user), 'monthly_intro_price_ngn':display.monthly_intro_price_ngn, 'monthly_price_ngn':display.monthly_price_ngn, 'server_time':now,'policy':current,'policy_revision':revision.pk if revision and revision.after==current else None,
                   'offline_hours':hours,'business_policy_version':business_version.pk if business_version else None,
                   'distribution_profile':getattr(settings,'CW_TRUST_DISTRIBUTION','store'),
                   'monthly_sales_enabled':display.monthly_sales_enabled,
                   'provider_checkout_enabled':provider_checkout,
                   'plans':catalogue(display,intro_eligible=eligible),'renewal_mode':'provider_dependent','provider_renewal_modes':{'google':'auto_renewing','paystack':'manual','opay':'manual'},'provider_recurring_available':{'paystack':recurring_available,'opay':False},'billing_url':billing_url(user,opay_available=provider_checkout['opay'],paystack_available=provider_checkout['paystack']) if (provider_checkout['paystack'] or provider_checkout['opay']) and any(availability(display).values()) and result['features']['account'] and result['state'] not in ('lifetime','complimentary','sponsored') else None})
    from .academic_quota_m24 import snapshot as quota_snapshot
    result['academic_quotas']=quota_snapshot()
    from cwic.models import TrustAccountState
    result['entitlement_version']=TrustAccountState.objects.filter(user=user).values_list('entitlement_version',flat=True).first() or 1
    return result

@transaction.atomic
def apply_policy(actor,proposed,expected,reason):
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner authorization required')
    proposed=validate_policy(proposed)
    if not isinstance(expected,dict) or set(expected)!=set(APPROVED) or any(type(v) is not int for v in expected.values()):raise ValueError('Expected current integer policy required')
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Approval reason required')
    CampusBusinessSettings.current()
    config=CampusBusinessSettings.objects.select_for_update().get(pk=1)
    before=values(config)
    if before!=expected:raise ValidationError('Policy changed; preview again before applying')
    from .business_m09 import current,publish_owner_configuration
    from .models import BusinessPolicyM09
    version,p=current()
    if (proposed['monthly_intro_price_ngn']*100,proposed['monthly_price_ngn']*100)!=(p['intro_price_kobo'],p['monthly_price_kobo']):
        raise ValidationError('Subscription pricing is read-only; use reviewed cumulative pricing migration')
    if (before['monthly_intro_price_ngn']*100,before['monthly_price_ngn']*100)!=(p['intro_price_kobo'],p['monthly_price_kobo']):
        raise ValidationError('Local pricing projection mismatch; reconcile before applying')
    target=dict(p,trial_days=proposed['trial_days'],offline_hours=proposed['offline_hours'])
    if before==proposed and target==p:return None
    latest=BusinessPolicyM09.objects.order_by('-pk').first()
    publish_owner_configuration(actor,target,reason,latest.pk if latest else 0)
    # Retired quarterly catalogue value is historical metadata, not a new sale.
    CampusBusinessSettings.objects.filter(pk=1).update(quarterly_price_ngn=proposed['quarterly_price_ngn'])
    config.refresh_from_db()
    after=values(config)
    if after!=proposed:raise ValidationError('Subscription policy projection did not converge')
    return SubscriptionPolicyRevision.objects.create(before=before,after=after,actor=actor,reason=reason.strip())
