"""Universal M09 policy registry and consumer synchronization.

All consumers resolve the same immutable BusinessPolicyM09 revision. There is no
process-local pricing/reward cache to drift between Django workers. The durable
consumer rows are an acknowledgement/outbox, not a second policy authority.
"""
import hashlib
import json
from django.db import transaction
from django.utils import timezone
from .business_rules_m09 import defaults, validate, subscription_sync_action
from .models import BusinessPolicyM09, BusinessPolicySyncM09

CONSUMERS = (
    'subscriptions', 'entitlements', 'referrals', 'ambassadors',
    'rewards', 'withdrawals', 'commercial', 'dashboards', 'notifications', 'legal', 'workers',
)


def digest(value):
    raw=json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
    return hashlib.sha256(raw).hexdigest()


def resolve(at=None):
    at=at or timezone.now()
    row=BusinessPolicyM09.objects.filter(effective_at__lte=at).order_by('-effective_at','-pk').first()
    return (row,validate(row.configuration)) if row else (None,defaults())


def projection(config, consumer):
    p=validate(config)
    if consumer=='subscriptions':
        return {k:p[k] for k in ('intro_price_kobo','monthly_price_kobo','intro_enabled','new_sales_enabled','trial_days','offline_hours')}
    if consumer=='entitlements':
        return {k:p[k] for k in ('feature_tiers','free_session_limit','free_session_window_days','apply_session_quota','registration_enabled','maintenance_mode')}
    if consumer=='referrals':
        return {k:p[k] for k in ('ordinary_commissions','ambassador_commissions','retention_rewards')}
    if consumer=='ambassadors':
        return {k:p[k] for k in ('founding_positions','reserve_positions','founding_university_ids','founding_years') if k in p}
    if consumer=='rewards':
        return {k:p[k] for k in ('achievement_tiers','achievement_paid_periods','achievement_window_months','campus_share_bps','role_share_bps','annual_profit_share_bps','profit_individual_bps')}
    if consumer=='withdrawals':
        return {k:p[k] for k in ('minimum_payout_kobo',)}
    if consumer=='commercial':
        return {k:p[k] for k in ('commercial_bps',)}
    if consumer=='notifications':
        return {k:p[k] for k in ('intro_price_kobo','monthly_price_kobo','intro_enabled','new_sales_enabled','trial_days','registration_enabled','maintenance_mode')}
    if consumer=='legal':
        return {k:p[k] for k in ('intro_price_kobo','monthly_price_kobo','intro_enabled','new_sales_enabled','trial_days','offline_hours')}
    if consumer in ('dashboards','workers'):
        return p
    raise ValueError('Unknown business policy consumer')


def consumer_snapshot(consumer, at=None):
    row,config=resolve(at)
    return {'policy_id':row.pk if row else None,'configuration_sha256':digest(config),
            'consumer':consumer,'projection_sha256':digest(projection(config,consumer)),
            'projection':projection(config,consumer)}


@transaction.atomic
def enqueue(policy):
    config=validate(policy.configuration)
    config_hash=digest(config)
    for consumer in CONSUMERS:
        BusinessPolicySyncM09.objects.get_or_create(policy=policy,consumer=consumer,
            defaults={'configuration_sha256':config_hash,'projection_sha256':digest(projection(config,consumer)),'state':'pending'})
    return len(CONSUMERS)


@transaction.atomic
def sync_pending(limit=100, now=None):
    if type(limit) is not int or not 1<=limit<=500: raise ValueError('Invalid policy sync batch')
    now=now or timezone.now()
    # Same lock order as publication and provider catalogue updates.
    from .models import CampusBusinessSettings
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    active_policy,_=resolve(now)
    if not active_policy:return {'checked':0,'synced':0,'review':0,'money_moved':False}
    enqueue(active_policy)
    rows=list(BusinessPolicySyncM09.objects.select_for_update().select_related('policy')
        .filter(state='pending',policy=active_policy,policy__effective_at__lte=now).order_by('pk')[:limit])
    synced=review=0
    for row in rows:
        row.attempts+=1
        try:
            with transaction.atomic():
                config=validate(row.policy.configuration)
                expected=digest(config)
                if expected!=row.configuration_sha256:
                    raise ValueError('Immutable policy fingerprint mismatch')
                # Resolve through the same registry used by all live consumers. A future
                # policy may be acknowledged only when it is the currently effective row.
                active,active_config=resolve(now)
                if not active or active.pk!=row.policy_id or digest(active_config)!=expected:
                    continue
                consumer_projection=projection(config,row.consumer)
                projection_hash=digest(consumer_projection)
                if row.projection_sha256 and row.projection_sha256!=projection_hash:
                    raise ValueError('Consumer projection fingerprint mismatch')
                row.projection_sha256=projection_hash
                if row.consumer=='subscriptions':
                    from .models import CampusBusinessSettings
                    settings_row=CampusBusinessSettings.objects.select_for_update().filter(pk=1).first()
                    if settings_row is None:
                        raise ValueError('CampusBusinessSettings row is missing; subscription policy cannot be acknowledged')
                    if settings_row:
                        settings_row.trial_days=config['trial_days'];settings_row.offline_hours=config['offline_hours']
                        from .models import ProviderPriceChangeM10
                        from .provider_prices_m10 import catalogue_rows_ready,configured_catalogues,sync_local_prices
                        provider_rows={x.provider:x for x in ProviderPriceChangeM10.objects.filter(policy=row.policy)}
                        same=(settings_row.monthly_intro_price_ngn*100,settings_row.monthly_price_ngn*100)==(config['intro_price_kobo'],config['monthly_price_kobo'])
                        confirmed=catalogue_rows_ready(provider_rows,config)
                        from .google_shared_pricing_r46 import pending_hold
                        if not confirmed and pending_hold(row.policy,provider_rows,settings_row):
                            # A price revision is published, but billing projection is
                            # explicitly pending and sales are held until readback.
                            row.state='pending';row.last_error='AwaitingProviderPriceReadback';row.save(update_fields=['attempts','state','last_error','projection_sha256'])
                            continue
                        if not same:
                            if not confirmed:
                                raise ValueError('Local price projection differs; independently confirmed provider prices required')
                            sync_local_prices(row.policy_id)
                            settings_row.refresh_from_db()
                            if (settings_row.monthly_intro_price_ngn*100,settings_row.monthly_price_ngn*100)!=(config['intro_price_kobo'],config['monthly_price_kobo']):
                                raise ValueError('Local subscription prices did not converge after provider confirmation')
                            settings_row.trial_days=config['trial_days'];settings_row.offline_hours=config['offline_hours']
                        # Acknowledging correct INTERNAL terms is not enabling sales.
                        # With live providers or unresolved rows, require readbacks.
                        # Existing subscription/renewal contracts never use this flag.
                        previous=row.policy.previous
                        explicitly_enabled=bool(previous and not validate(previous.configuration)['new_sales_enabled'])
                        settings_row.monthly_sales_enabled=bool(config['new_sales_enabled'] and (
                            confirmed or (not provider_rows and not configured_catalogues() and
                                (settings_row.monthly_sales_enabled or explicitly_enabled))))
                        settings_row.save(update_fields=['trial_days','offline_hours','monthly_sales_enabled'])
                row.state='synced';row.last_error='';row.synced_at=now;synced+=1
        except Exception as exc:
            if row.consumer=='subscriptions':
                CampusBusinessSettings.objects.filter(pk=1).update(monthly_sales_enabled=False)
            row.state='review';row.last_error=type(exc).__name__[:120];review+=1
        row.save(update_fields=['attempts','state','last_error','synced_at','projection_sha256'])
    return {'checked':len(rows),'synced':synced,'review':review,'money_moved':False}


def status(policy_id=None):
    row,config=resolve()
    if policy_id is not None:
        row=BusinessPolicyM09.objects.filter(pk=policy_id).first()
    if not row:
        return {'policy_id':None,'consumers':{name:'default' for name in CONSUMERS}}
    rows={r.consumer:r for r in BusinessPolicySyncM09.objects.filter(policy=row)}
    config=validate(row.configuration);expected=digest(config)
    consumers={}
    for name in CONSUMERS:
        observed=rows.get(name); wanted=digest(projection(config,name))
        valid=bool(observed and observed.configuration_sha256==expected and observed.projection_sha256==wanted)
        consumers[name]={'state':('review' if observed and not valid else observed.state if observed else 'pending'),
                         'projection_sha256':observed.projection_sha256 if observed else '',
                         'expected_projection_sha256':wanted,'projection_verified':valid}
    return {'policy_id':row.pk,'configuration_sha256':expected,'consumers':consumers,
            'scope':'registry_projection_acknowledgement_not_runtime_consumer_or_financial_activation'}


@transaction.atomic
def retry_review(actor,policy_id,consumer='all',reason=''):
    from .business_m09 import owner,audit
    owner(actor)
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Owner retry reason required')
    from .models import CampusBusinessSettings
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    policy=BusinessPolicyM09.objects.select_for_update().get(pk=policy_id)
    active,_=resolve()
    if not active or active.pk!=policy.pk:raise ValueError('Only the current effective policy can be retried')
    rows=BusinessPolicySyncM09.objects.select_for_update().filter(policy=policy,state='review')
    if consumer!='all':
        if consumer not in CONSUMERS:raise ValueError('Unknown policy consumer')
        rows=rows.filter(consumer=consumer)
    count=rows.update(state='pending',last_error='')
    audit('business_policy_consumer_sync_retry',{'policy':policy.pk,'consumer':consumer,'count':count,'reason':reason.strip()})
    return {'policy_id':policy.pk,'consumer':consumer,'requeued':count}



def prospective_display(local, at=None):
    """Canonical read-only catalogue; never writes a provider or local price.

    The stored billing projection remains independently checked before charging.
    A drifted projection cannot advertise available new sales.
    """
    from copy import copy
    from .provider_prices_m10 import checkout_allowed
    row,p=resolve(at)
    displayed=copy(local)
    displayed.monthly_intro_price_ngn=p['intro_price_kobo']//100
    displayed.monthly_price_ngn=p['monthly_price_kobo']//100
    displayed.trial_days=p['trial_days'];displayed.offline_hours=p['offline_hours']
    displayed.monthly_sales_enabled=bool(
        getattr(local,'pk',None)==1 and local.monthly_sales_enabled and p['new_sales_enabled'] and
        (local.monthly_intro_price_ngn,local.monthly_price_ngn)==(displayed.monthly_intro_price_ngn,displayed.monthly_price_ngn) and
        (checkout_allowed('google',policy_snapshot=(row,p),local=local) or checkout_allowed('paystack',policy_snapshot=(row,p),local=local)))
    return row,p,displayed


def pricing_disclosure():
    from .models import CampusBusinessSettings
    from .provider_prices_m10 import checkout_allowed
    row,p=resolve()
    stored=CampusBusinessSettings.objects.filter(pk=1).first()
    intro=p['intro_price_kobo']//100
    monthly=p['monthly_price_kobo']//100
    paystack_ready=bool(stored and checkout_allowed('paystack',policy_snapshot=(row,p),local=stored))
    ready=bool(paystack_ready or (stored and checkout_allowed('google',policy_snapshot=(row,p),local=stored)))
    paragraphs=[f"First eligible paid month: ₦{intro:,}. Subsequent monthly price: ₦{monthly:,}." if p['intro_enabled'] else f"Monthly price: ₦{monthly:,}. No introductory offer is currently enabled.",
        'Existing paid periods and recurring agreements retain their verified historical terms; any change to an existing agreement requires applicable notice and consent.']
    if not ready:paragraphs.append('New sales are unavailable until the applicable payment catalogue and internal policy agree.')
    return {'policy_id':row.pk if row else None,'intro_ngn':intro,'intro_enabled':p['intro_enabled'],'monthly_ngn':monthly,'new_sales_ready':ready,'paystack_ready':paystack_ready,'monthly_kobo':monthly*100,'paragraphs':paragraphs,'configuration_sha256':digest(p)}


def effective_consumer_status():
    """Read actual prospective policy sources; do not treat outbox hashes as acceptance.

    Existing agreement/binding/ledger snapshots are contractual evidence, not drift.
    This is a runtime inspection of selected service inputs, not a provider test.
    """
    from .models import CampusBusinessSettings
    from .withdrawal_policy_m14 import active_minimum
    from .personal_policy_m13 import latest, available
    from .financial_core_m14 import activation_for
    from .business_rules_m09 import PROGRAMME_KEYS, programme_values, forecast
    from django.conf import settings
    row,p=resolve();pid=row.pk if row else None
    def result(state,policy_id=pid,detail=''):
        return {'state':state,'policy_id':policy_id,'detail':detail}
    consumers={}
    stored=CampusBusinessSettings.objects.filter(pk=1).first()
    prices=pricing_disclosure()
    prices_match=bool(stored and (stored.monthly_intro_price_ngn*100,stored.monthly_price_ngn*100)==(p['intro_price_kobo'],p['monthly_price_kobo']))
    consumers['subscriptions']=result('matched_read_only' if prices_match else 'review',detail='Dedicated owner price revisions require actual provider readback before new sales')
    consumers['legal_disclosure']=result('current_policy_price' if prices_match else 'provider_review',detail='Immutable published body retained; prospective price disclosure rendered separately')
    consumers['renewal_consent']=result('current_local_price' if prices_match else 'review',detail='Existing agreements use verified price snapshots; new consent checks exact amount')
    consumers['entitlements']=result('matched' if stored and (stored.trial_days,stored.offline_hours)==(p['trial_days'],p['offline_hours']) else 'review',detail='Feature and quota policies read effective revision directly')
    minimum_row,minimum=active_minimum()
    consumers['withdrawals']=result('matched' if minimum==p['minimum_payout_kobo'] else 'review',minimum_row.policy_id if minimum_row else None,'New request threshold; historical requests frozen')
    personal=latest()
    if personal and available():
        same=programme_values(personal.policy.configuration,'personal_ledger')==programme_values(p,'personal_ledger')
        consumers['personal_referrals']=result('matched' if same else 'review',personal.policy_id,'New eligible bindings; accepted historical bindings and appointment agreements remain frozen')
    else:
        from .commerce_rules_m01 import REWARDS
        cash_mode=getattr(settings,'CW_STUDENT_CASH_REFERRALS','disabled')
        mismatch=cash_mode in ('all','plus') and p['ordinary_commissions']!=list(REWARDS)
        consumers['personal_referrals']=result('review' if mismatch else 'inactive_or_legacy',None,'Prospective programme not authorized; existing legacy cash terms unchanged')
    for name in sorted(PROGRAMME_KEYS):
        activation=activation_for(name)
        if not activation:
            consumers[name]=result('inactive',None,'Not activated; publishing cannot enable a programme')
        else:
            same=programme_values(activation.policy.configuration,name)==programme_values(p,name)
            gate=not settings.DEBUG and getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False) and all(getattr(settings,k,False) for k in ('CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED'))
            consumers[name]=result('matched' if same and gate else 'review',activation.policy_id,'New eligible events; accrued amounts and closed windows remain frozen')
    consumers['commercial']=result('effective_for_new_leads',detail='Signed agreements and earlier submitted terms retain their recorded rates')
    try:
        f=forecast(p,1,12,10000,0,0)
        consumers['forecast']=result('effective_policy',detail='Illustrative gross for 12 paid months (kobo): '+str(f['gross_kobo']))
    except ValueError:
        consumers['forecast']=result('review',detail='Configured amounts exceed a supported forecast bound')
    consumers['subscription_reminders']=result('current_policy' if prices_match else 'review',detail='Delivery rechecks the current prospective offer; existing agreements retain verified amounts')
    consumers['legacy_student_rewards']=result('historical_only',detail='New attribution after a prospective activation requires its binding; preactivation M01 terms remain frozen')
    consumers['legacy_partner_rewards']=result('contractual_legacy',detail='Separately scoped partner attribution and payout schedules are not ordinary student or ambassador policy')
    consumers['dashboard_policy']=result('effective_policy',detail='Read-only snapshot; live client refresh still required')
    return {'policy_id':pid,'consumers':consumers,'scope':'actual_prospective_input_comparison_not_provider_or_device_acceptance','price_editing_enabled':True}


def verify_publication(policy,*,allow_pending_price=False):
    """Verify all durable acknowledgements AND actual prospective activation inputs.

    Called inside the publication transaction under the shared settings lock.
    Inactive programmes and frozen historic contracts are intentionally not drift.
    """
    active,config=resolve()
    if active is None or active.pk!=policy.pk or digest(config)!=digest(validate(policy.configuration)):
        raise ValueError('Published policy is not the effective immutable revision')
    observed=status(policy.pk)['consumers']
    pending_price=False
    if allow_pending_price:
        from .models import CampusBusinessSettings,ProviderPriceChangeM10
        from .google_shared_pricing_r46 import pending_hold
        local=CampusBusinessSettings.objects.get(pk=1)
        rows={r.provider:r for r in ProviderPriceChangeM10.objects.filter(policy=policy)}
        pending_price=pending_hold(policy,rows,local)
    if set(observed)!=set(CONSUMERS) or any(not v['projection_verified'] or (v['state']!='synced' and not (name=='subscriptions' and pending_price and v['state']=='pending')) for name,v in observed.items()):
        raise ValueError('Incomplete durable consumer acknowledgements')
    actual=effective_consumer_status()['consumers']
    required=('subscriptions','entitlements','withdrawals','personal_referrals','achievement','campus','profit','personal_ledger','unified_withdrawals','forecast')
    bad=[name for name in required if actual[name]['state']=='review' and not (name=='subscriptions' and pending_price)]
    if bad:raise ValueError('Effective consumer verification failed: '+','.join(bad))
    return {'policy_id':policy.pk,'consumer_count':len(observed),'verified':not pending_price,'billing_pending':pending_price}


@transaction.atomic
def audit_effective():
    """Worker drift check. Never re-enable a held sale or create an activation."""
    from .models import CampusBusinessSettings
    CampusBusinessSettings.current()
    local=CampusBusinessSettings.objects.select_for_update().get(pk=1)
    row,p=resolve()
    actual=effective_consumer_status()['consumers']
    if row:
        ack=status(row.pk)['consumers']
        ack_review=sorted(k for k,v in ack.items() if v['state']!='synced' or not v['projection_verified'])
    else:ack_review=[]
    reviews=sorted(k for k,v in actual.items() if v['state']=='review')
    if ('subscriptions' in reviews or 'subscriptions' in ack_review or not p['new_sales_enabled']) and local.monthly_sales_enabled:
        CampusBusinessSettings.objects.filter(pk=1).update(monthly_sales_enabled=False)
    return {'policy_id':row.pk if row else None,'configuration_sha256':digest(p),'projection_review':ack_review,'actual_review':reviews,'money_moved':False}
