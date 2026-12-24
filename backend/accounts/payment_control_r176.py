"""Owner-configured suspension of new purchases only; static release gates stay authoritative."""
from django.conf import settings
from django.db import transaction
from . import campaigns_r64 as svc
from .business_m09 import owner
from .executive_action_rules_r176 import validate
KIND='payment_availability_r176'
DEFAULT={'website':True,'paystack':True,'google':True,'opay_sandbox':False}

def current():
    row=svc.latest(KIND,'global')
    return (row.pk,validate('payments',row.payload['config'])) if row else (0,dict(DEFAULT))

def readiness():
    from .group_f_r75 import activation_ready
    from .google_live_m01 import configured as google_ready
    from .provider_prices_m10 import checkout_allowed,current as current_policy,default_catalogue_status,catalogue_projection,catalogue_rows_ready
    from .models import ProviderPriceChangeM10
    from .platform_checkout_rules_m25c import verified_public_origin
    from .paystack_service import checkout_configured
    mode=getattr(settings,'CW_GOOGLE_PLAY_PURCHASE_MODE','billing')
    config=current()[1]
    release=bool(activation_ready())
    website=bool(getattr(settings,'CW_SUBSCRIPTION_EXTERNAL_CHECKOUT',False) and verified_public_origin(getattr(settings,'CAMPUS_WALK_PUBLIC_URL','')))
    policy,terms=current_policy()
    def recorded(provider):
        if policy is None:
            r=default_catalogue_status()
            return r.get('configuration_sha256')==catalogue_projection(terms) and r.get('providers',{}).get(provider,{}).get('matches') is True
        rows={r.provider:r for r in ProviderPriceChangeM10.objects.filter(policy=policy)}
        return provider in rows and catalogue_rows_ready(rows,terms)
    paystack=bool(recorded('paystack') and checkout_configured() and getattr(settings,'CW_PAYSTACK_LIVE_CHECKOUT',False) and getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_') and checkout_allowed('paystack',ignore_owner_switch=True))
    google=bool(recorded('google') and mode=='billing' and getattr(settings,'CW_TRUST_DISTRIBUTION','store')=='store' and google_ready() and checkout_allowed('google',ignore_owner_switch=True))
    from .opay_checkout_m51a import sandbox_configured
    return {'opay_sandbox_configured':sandbox_configured(),'opay_sandbox_new_checkout_ready':bool(config['website'] and config['opay_sandbox'] and sandbox_configured(new=True)),'opay_production_enabled':False,'opay_recurring_enabled':False,'release_evidence_ready':release,'google_build_mode':mode,'website_origin_configured':website,'paystack_configured_and_price_ready':paystack,'google_configured_and_price_ready':google,'website_new_checkout_ready':bool(release and website and paystack and config['website'] and config['paystack']),'google_new_checkout_ready':bool(release and google and config['google']),'live_acceptance_claimed':False}

def allows(channel):
    if channel not in DEFAULT:return False
    return current()[1][channel]

@transaction.atomic
def publish(actor,expected,config,reason):
    owner(actor);svc.lock();row=svc.latest(KIND,'global');svc.require_revision(row,expected)
    config=validate('payments',config);before=current()[1]
    if config['opay_sandbox'] and not before['opay_sandbox']:
        from .opay_checkout_m51a import sandbox_configured
        if not sandbox_configured(new=True):raise ValueError('Explicit sandbox configuration required')
    if any(config[k] and not before[k] for k in ('website','paystack','google')):
        ready=readiness()
        if not ready['release_evidence_ready']:raise ValueError('Exact release acceptance required to reactivate new purchases')
        if config['google'] and not before['google'] and not ready['google_configured_and_price_ready']:raise ValueError('Verified Google Play readiness required')
        if any(config[k] and not before[k] for k in ('website','paystack')) and not (ready['website_origin_configured'] and ready['paystack_configured_and_price_ready']):raise ValueError('Verified website and Paystack readiness required')
    return svc.append(KIND,'global',{'config':config,'previous_config':before,'reason':reason,'previous_revision':expected},actor)
