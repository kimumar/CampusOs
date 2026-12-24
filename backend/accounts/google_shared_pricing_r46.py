"""Dedicated shared price-only owner action. No independent pricing authority.

The existing BusinessPolicyM09 registry is the sole policy source. A pending
provider readback is deliberately distinct from a synced local billing price.
No existing subscriber price migration is requested by this action.
"""
from django.conf import settings
from django.db import transaction
from cwic.models import DomainEvent
from cwic.services import record_event
from .business_rules_m09 import validate
from .business_forms_m09 import whole,LOCKED_PRICING
from .business_m09 import owner,current
from .policy_runtime_m09 import digest

KIND='business.shared_price_pending_r46'


def price_config(p,intro,monthly,enabled):
    if enabled not in (None,'yes'):raise ValueError('Invalid introductory option')
    p=validate(p)
    p.update(intro_price_kobo=whole(intro)*100,monthly_price_kobo=whole(monthly)*100,intro_enabled=enabled=='yes')
    from .personal_policy_rules_m13 import supported_policy
    return supported_policy(p)


def verify_price_change(actor,old,config,business):
    owner(actor)
    if settings.DEBUG or not all(getattr(settings,n,False) for n in ('CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED')):
        raise ValueError('Secure owner pricing workflow unavailable')
    changed={k for k in config if config[k]!=old[k]}
    if not changed or not changed<=set(LOCKED_PRICING):raise ValueError('Only explicit prospective subscription price changes allowed')
    if (business.monthly_intro_price_ngn*100,business.monthly_price_ngn*100)!=(old['intro_price_kobo'],old['monthly_price_kobo']):raise ValueError('Resolve earlier provider price projection before another revision')
    from .provider_prices_m10 import configured_catalogues
    if not configured_catalogues():raise ValueError('Configure at least one live payment provider before editing prices')
    # The fixed legacy personal reward evaluator cannot safely assign new
    # arbitrary price cohorts. Require the existing prospective programme and
    # no unmigrated legacy student attributions when cash rewards are enabled.
    if getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled') in ('all','plus'):
        from .personal_policy_m13 import available,latest
        from .models import StudentReferralAttribution,ReferralPolicyBindingM13
        activation=latest()
        if not available() or activation is None or StudentReferralAttribution.objects.exclude(pk__in=ReferralPolicyBindingM13.objects.filter(personal_activation__isnull=False).values('attribution_id')).exists():
            raise ValueError('Resolve legacy student cash reward bindings before changing their price cohort')


def record_pending(policy,providers):
    config=validate(policy.configuration)
    return record_event(key=f'google-shared-price:{policy.pk}',kind=KIND,payload={'policy':policy.pk,'configuration_sha256':digest(config),'providers':sorted(providers),'intro_price_kobo':config['intro_price_kobo'],'monthly_price_kobo':config['monthly_price_kobo'],'intro_enabled':config['intro_enabled'],'existing_subscribers_migrated':False})


def pending_hold(policy,rows,local):
    event=DomainEvent.objects.filter(key=f'google-shared-price:{policy.pk}',kind=KIND).first()
    if not event:return False
    p=event.payload;config=validate(policy.configuration)
    if p!={'policy':policy.pk,'configuration_sha256':digest(config),'providers':sorted(rows),'intro_price_kobo':config['intro_price_kobo'],'monthly_price_kobo':config['monthly_price_kobo'],'intro_enabled':config['intro_enabled'],'existing_subscribers_migrated':False}:
        raise ValueError('Shared price publication evidence conflict')
    if not rows or any((r.requested_intro_kobo,r.requested_monthly_kobo)!=(config['intro_price_kobo'],config['monthly_price_kobo']) for r in rows.values()):raise ValueError('Provider price revision mismatch')
    from .provider_prices_m10 import catalogue_rows_ready
    if catalogue_rows_ready(rows,config):return False
    if local.monthly_sales_enabled:raise ValueError('Unconfirmed price revision must hold new sales')
    return True


@transaction.atomic
def publish_price(actor,expected,intro,monthly,enabled,reason):
    owner(actor)
    from .models import CampusBusinessSettings,BusinessPolicyM09
    from .business_m09 import publish_owner_configuration
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    active,p=current();latest=BusinessPolicyM09.objects.order_by('-pk').first()
    if type(expected) is not int or expected!=(latest.pk if latest else 0) or latest and (active is None or active.pk!=latest.pk):raise ValueError('Stale or future price policy')
    if active:
        from .provider_prices_m10 import catalogue_rows_ready
        from .models import ProviderPriceChangeM10
        existing={r.provider:r for r in ProviderPriceChangeM10.objects.filter(policy=active)}
        if DomainEvent.objects.filter(key=f'google-shared-price:{active.pk}',kind=KIND).exists() and not catalogue_rows_ready(existing,p):raise ValueError('Previous price change is awaiting provider verification')
    return publish_owner_configuration(actor,price_config(p,intro,monthly,enabled),reason,expected,_price_only=True)
