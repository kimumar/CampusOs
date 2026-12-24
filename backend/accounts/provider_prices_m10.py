"""Owner-authorized provider price synchronization for M10.

Planning revisions never change a charge. A provider write is an explicit,
version-bound operation followed by provider readback. Existing subscriber price
cohorts are preserved by default; Google legacy-cohort migration is a separate
opt-in operation. No provider write runs during import, validation or packaging.
"""
import copy
import hashlib
import json
from datetime import datetime
from urllib.parse import quote, urlencode
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .business_m09 import owner, current, audit
from .models import (BusinessPolicyM09, CampusBusinessSettings, ProviderPriceChangeM10)
from .commerce_rules_m01 import PRODUCT, BASE_PLAN, INTRO_OFFER
from .provider_prices_m10_rules import google_prices, paystack_prices


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()


def _live_write_gate(actor):
    owner(actor)
    if settings.DEBUG or not all(getattr(settings, key, False) for key in (
        'CW_OWNER_MFA_REQUIRED', 'CW_TRUST_REQUIRED', 'CWIC_CANDIDATE_ENABLED',
        'CW_M10_PROVIDER_WRITES_ENABLED')):
        raise ValueError('Provider price writes are not enabled in this production environment')


def _regions_version():
    value=getattr(settings,'CW_GOOGLE_REGIONS_VERSION','')
    if not isinstance(value,str) or not value.strip() or len(value)>24:
        raise ValueError('Configure the Google Play regional price version before writing prices')
    return value.strip()


def _read_catalogue(provider,p):
    """Strict GET-only readback; credentials and raw provider bodies stay private."""
    if settings.DEBUG or not all(getattr(settings,n,False) for n in ('CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED')):
        raise ValueError('Live catalogue review unavailable')
    if provider=='google':
        from .google_billing_m01 import publisher,GoogleUnavailable
        try:
            product=publisher('GET','/subscriptions/'+PRODUCT)
            offer=publisher('GET','/subscriptions/'+PRODUCT+'/basePlans/'+BASE_PLAN+'/offers/'+INTRO_OFFER)
        except GoogleUnavailable:raise ValueError('Google catalogue readback unavailable') from None
        result=google_prices(product,offer,p)
        snapshot={'product':product,'offer':offer}
    elif provider=='paystack':
        from .paystack_service import management_call,PaystackUnavailable
        from .paystack_live_m01 import configured
        code=getattr(settings,'CW_PAYSTACK_MONTHLY_LIVE_PLAN','')
        if not configured():raise ValueError('Live Paystack renewal plan unavailable')
        try:
            plan=management_call('GET','/plan/'+code)
            if plan.get('domain')!='live':raise ValueError('Live plan required')
            result=paystack_prices(plan,code,p)
            snapshot=plan
        except PaystackUnavailable:raise ValueError('Paystack catalogue readback unavailable') from None
    else:raise ValueError('Unknown provider')
    return {**result,'provider':provider,'snapshot_sha256':_hash(snapshot)}


def inspect(actor,provider,policy=None):
    owner(actor)
    version,active=current()
    version=policy or version
    p=version.configuration if version else active
    result=_read_catalogue(provider,p)
    return {**result,'policy_version':version.pk if version else None,'provider_readback':True,
            'billing_activation':False,'historical_price_migration':False}


def _ngn_money(kobo):
    if type(kobo) is not int or kobo<=0:raise ValueError('Positive NGN price required')
    return {'currencyCode':'NGN','units':str(kobo//100),'nanos':(kobo%100)*10_000_000}


def _google_write(policy):
    from .google_billing_m01 import publisher,GoogleUnavailable
    region_version=_regions_version()
    product=publisher('GET','/subscriptions/'+PRODUCT)
    offer=publisher('GET','/subscriptions/'+PRODUCT+'/basePlans/'+BASE_PLAN+'/offers/'+INTRO_OFFER)
    current_result=google_prices(product,offer,policy.configuration)
    if current_result['matches']:
        readback={'product':product,'offer':offer}
        return {'before':{'monthly_kobo':current_result['monthly_kobo'],'intro_kobo':current_result['intro_kobo'],'intro_active':current_result['intro_active']},'after':current_result,'write_response_sha256':_hash({'already_matches':True}),'readback_sha256':_hash(readback)}
    product_body=copy.deepcopy(product)
    bases=product_body.get('basePlans')
    if not isinstance(bases,list):raise ValueError('Google base plan catalogue is malformed')
    base_matches=[b for b in bases if isinstance(b,dict) and b.get('basePlanId')==BASE_PLAN]
    if len(base_matches)!=1:raise ValueError('Google monthly base plan is missing or ambiguous')
    base=base_matches[0]
    regions=base.get('regionalConfigs')
    if not isinstance(regions,list):raise ValueError('Google regional pricing is missing')
    ng=[r for r in regions if isinstance(r,dict) and r.get('regionCode')=='NG']
    if len(ng)!=1:raise ValueError('Nigeria regional price is missing or ambiguous')
    ng[0]['price']=_ngn_money(policy.configuration['monthly_price_kobo'])
    query=urlencode({'updateMask':'basePlans','regionsVersion.version':region_version})
    path='/subscriptions/'+PRODUCT+'?'+query
    response=publisher('PATCH',path,product_body)
    # Update the first-month offer only through its provider catalogue resource.
    offer_state=offer.get('state')
    intro_enabled=policy.configuration['intro_enabled']
    if intro_enabled:
        phases=copy.deepcopy(offer.get('phases'))
        if not isinstance(phases,list) or len(phases)!=1:
            raise ValueError('Only the approved single first-month offer can be updated')
        phase_regions=phases[0].get('regionalConfigs')
        if not isinstance(phase_regions,list):raise ValueError('Google introductory regional phase is missing')
        phase_ng=[r for r in phase_regions if isinstance(r,dict) and r.get('regionCode')=='NG']
        if len(phase_ng)!=1:raise ValueError('Google introductory Nigeria phase is missing or ambiguous')
        phase_ng[0]['price']=_ngn_money(policy.configuration['intro_price_kobo'])
        offer_query=urlencode({'updateMask':'phases','regionsVersion.version':region_version})
        offer_path='/subscriptions/'+PRODUCT+'/basePlans/'+BASE_PLAN+'/offers/'+INTRO_OFFER+'?'+offer_query
        publisher('PATCH',offer_path,{'packageName':offer.get('packageName'),'productId':PRODUCT,'basePlanId':BASE_PLAN,'offerId':INTRO_OFFER,'phases':phases})
        if offer_state!='ACTIVE':publisher('POST','/subscriptions/'+PRODUCT+'/basePlans/'+BASE_PLAN+'/offers/'+INTRO_OFFER+':activate',{})
    elif offer_state=='ACTIVE':
        publisher('POST','/subscriptions/'+PRODUCT+'/basePlans/'+BASE_PLAN+'/offers/'+INTRO_OFFER+':deactivate',{})
    after_product=publisher('GET','/subscriptions/'+PRODUCT)
    after_offer=publisher('GET','/subscriptions/'+PRODUCT+'/basePlans/'+BASE_PLAN+'/offers/'+INTRO_OFFER)
    result=google_prices(after_product,after_offer,policy.configuration)
    if not result['matches']:raise ValueError('Google provider readback does not match the requested policy')
    return {'before':{'monthly_kobo':current_result['monthly_kobo'],'intro_kobo':current_result['intro_kobo'],'intro_active':current_result['intro_active']},
            'after':result,'write_response_sha256':_hash(response),'readback_sha256':_hash({'product':after_product,'offer':after_offer})}


def _paystack_write(policy):
    from .paystack_service import management_call,PaystackUnavailable
    from .paystack_live_m01 import configured
    if not configured():raise ValueError('Paystack live recurring plan is not configured')
    code=getattr(settings,'CW_PAYSTACK_MONTHLY_LIVE_PLAN','')
    if not isinstance(code,str) or not code.startswith('PLN_'):raise ValueError('Monthly Paystack plan code is unavailable')
    before=management_call('GET','/plan/'+code)
    prior=paystack_prices(before,code,policy.configuration)
    if prior['matches']:
        return {'before':{'monthly_kobo':before.get('amount'),'plan_code':before.get('plan_code')},'after':prior,'write_response_sha256':_hash({'already_matches':True}),'readback_sha256':_hash(before),'existing_subscribers_migrated':False}
    # Preserve every existing subscriber's agreed price. Only future subscriptions
    # use the changed plan amount. Existing cohort migration is separate and opt-in.
    response=management_call('PUT','/plan/'+code,{
        'amount':policy.configuration['monthly_price_kobo'],
        'interval':'monthly','currency':'NGN','update_existing_subscriptions':False,
    })
    after=management_call('GET','/plan/'+code)
    result=paystack_prices(after,code,policy.configuration)
    if not result['matches']:raise ValueError('Paystack provider readback does not match the requested policy')
    return {'before':{'monthly_kobo':before.get('amount'),'plan_code':before.get('plan_code')},
            'after':result,'write_response_sha256':_hash(response),'readback_sha256':_hash(after),
            'existing_subscribers_migrated':False}


def apply_provider_price(actor,provider,policy_id,reason,retry=False):
    _live_write_gate(actor)
    if provider not in ('google','paystack') or not isinstance(reason,str) or not 1<=len(reason.strip())<=240:
        raise ValueError('Provider and written owner reason required')
    CampusBusinessSettings.current()
    with transaction.atomic():
        CampusBusinessSettings.objects.select_for_update().get(pk=1)
        policy=BusinessPolicyM09.objects.select_for_update().get(pk=policy_id)
        active,_=current()
        if not active or active.pk!=policy.pk:raise ValueError('Only the currently effective policy can be applied to provider products')
        from .business_rules_m09 import validate
        config=validate(policy.configuration)
        row,created=ProviderPriceChangeM10.objects.get_or_create(policy=policy,provider=provider,defaults={
            'requested_intro_kobo':config['intro_price_kobo'],'requested_monthly_kobo':config['monthly_price_kobo'],
            'reason':reason.strip(),'actor':actor,'state':'prepared'})
        row=ProviderPriceChangeM10.objects.select_for_update().get(pk=row.pk)
        if not created:
            if (row.requested_intro_kobo,row.requested_monthly_kobo)!=(config['intro_price_kobo'],config['monthly_price_kobo']):
                raise ValueError('Existing provider request is bound to different prices')
            if row.state in ('confirmed','migration_requested'):
                sync_local_prices(policy.pk)
                return row
            if row.state=='applying':raise ValueError('Provider operation already started or migrated; inspect before retry')
            if row.state in ('review','failed') and retry is not True:raise ValueError('Explicit retry confirmation required after provider review')
        if ProviderPriceChangeM10.objects.filter(state='applying').exclude(pk=row.pk).exists():
            raise ValueError('Another provider catalogue operation is in progress')
        if BusinessPolicyM09.objects.filter(effective_at__gt=timezone.now()).exists():
            raise ValueError('Resolve scheduled policy revisions before changing provider catalogue')
        CampusBusinessSettings.objects.filter(pk=1).update(monthly_sales_enabled=False)
        row.state='applying';row.error_class='';row.reason=reason.strip();row.before_snapshot={**row.before_snapshot,'manual_readback_only':False};row.save(update_fields=['state','error_class','reason','before_snapshot'])
    # Serialize the external operation against owner readback. The durable
    # applying intent survives process loss; a reconciler may inspect it only
    # after the business lock is available. Never overwrite a newer state.
    error=None
    with transaction.atomic():
        CampusBusinessSettings.objects.select_for_update().get(pk=1)
        row=ProviderPriceChangeM10.objects.select_for_update().get(pk=row.pk)
        if row.state!='applying':
            raise ValueError('Provider operation was reconciled before execution; inspect current state')
        try:
            result=_google_write(policy) if provider=='google' else _paystack_write(policy)
        except Exception as exc:
            row.state='review';row.error_class=type(exc).__name__[:100];row.save(update_fields=['state','error_class'])
            audit('provider_price_write_review',{'provider':provider,'policy':policy.pk,'change':row.pk,'error_class':row.error_class})
            error='Provider write or readback requires owner review; new checkout remains blocked'
        else:
            row.before_snapshot=result['before'];row.after_snapshot=result['after']
            row.provider_response_sha256=result['write_response_sha256'];row.readback_sha256=result['readback_sha256']
            row.state='confirmed';row.applied_at=timezone.now();row.verified_at=timezone.now()
            row.save(update_fields=['before_snapshot','after_snapshot','provider_response_sha256','readback_sha256','state','applied_at','verified_at'])
            audit('provider_price_write_confirmed',{'provider':provider,'policy':policy.pk,'change':row.pk,'readback_sha256':row.readback_sha256})
    if error:raise ValueError(error)
    sync_local_prices(policy.pk)
    return row


def configured_catalogues():
    """Only live, actually configured integrations can be polled automatically."""
    from .google_live_m01 import configured as google_configured
    from .paystack_live_m01 import configured as paystack_configured
    return {name for name, enabled in (('google', google_configured()),
        ('paystack', paystack_configured())) if enabled}


def required_catalogues(rows):
    # Never discard an existing operation simply because a provider switch is off.
    return configured_catalogues() | set(rows)


def catalogue_rows_ready(rows, config):
    required=required_catalogues(rows)
    return bool(required and set(rows)==required and all(
        r.state in ('confirmed','migration_requested') and not r.error_class and
        r.readback_sha256 and r.verified_at and
        (r.requested_intro_kobo,r.requested_monthly_kobo)==
        (config['intro_price_kobo'],config['monthly_price_kobo'])
        for r in rows.values()))


def catalogue_projection(config):
    return _hash({k:config[k] for k in ('intro_price_kobo','monthly_price_kobo','intro_enabled')})


def manual_readback_row(row):
    return (row.before_snapshot.get('manual_readback_only') is True and
        not row.provider_response_sha256 and not row.applied_at and
        not row.after_snapshot.get('legacy_migration'))


def reconcile_provider_price(actor,provider,policy_id):
    """GET-only manual-change verification, including missing and previously confirmed intents."""
    owner(actor)
    if provider not in ('google','paystack'):raise ValueError('Unknown provider')
    if settings.DEBUG or not all(getattr(settings,n,False) for n in ('CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED')):
        raise ValueError('Provider readback reconciliation unavailable')
    with transaction.atomic():
        CampusBusinessSettings.current();business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
        policy,config=current()
        if not policy or policy.pk!=policy_id:raise ValueError('Provider readback policy is no longer effective')
        row,_=ProviderPriceChangeM10.objects.get_or_create(policy=policy,provider=provider,defaults={
            'actor':actor,'reason':'Manual gateway configuration readback','state':'prepared',
            'before_snapshot':{'manual_readback_only':True},
            'requested_intro_kobo':config['intro_price_kobo'],'requested_monthly_kobo':config['monthly_price_kobo']})
        row=ProviderPriceChangeM10.objects.select_for_update().get(pk=row.pk)
        if (row.requested_intro_kobo,row.requested_monthly_kobo)!=(config['intro_price_kobo'],config['monthly_price_kobo']):
            raise ValueError('Provider operation price identity conflict')
        # A crash can leave applying before its writer obtains the lock. Taking
        # this lock and changing its state fences that writer; no write is repeated.
        previous_state=row.state
        try:
            result=inspect(actor,provider,policy)
        except Exception as exc:
            result=None;error=type(exc).__name__[:100]
        else:
            error='' if result.get('matches') else 'CatalogueMismatch'
        if result is not None:
            snapshot={k:v for k,v in result.items() if k not in ('provider_readback','billing_activation','historical_price_migration')}
            legacy=row.after_snapshot.get('legacy_migration')
            if legacy:snapshot['legacy_migration']=legacy
            row.after_snapshot=snapshot;row.readback_sha256=result['snapshot_sha256'];row.verified_at=timezone.now()
        row.error_class=error
        row.state='review' if error else ('migration_requested' if row.after_snapshot.get('legacy_migration') else 'confirmed')
        row.save(update_fields=['state','after_snapshot','readback_sha256','verified_at','error_class'])
        if error:
            business.monthly_sales_enabled=False;business.save(update_fields=['monthly_sales_enabled'])
        else:sync_local_prices(policy.pk)
        if previous_state!=row.state or error:
            audit('provider_price_readback_reconciled',{'provider':provider,'policy':policy.pk,'change':row.pk,'state':row.state,'error_class':error,'readback_sha256':row.readback_sha256})
        return row


def default_catalogue_status():
    from cwic.models import DomainEvent
    event=DomainEvent.objects.filter(kind='business.default_catalogues_r34').order_by('-pk').first()
    return event.payload if event else {}


def reconcile_manual_catalogues():
    """Periodic GET-only verification, including single-provider configurations.

    Each provider check is an independent operation. Default-policy evidence is
    committed only if the same prospective price is still authoritative.
    """
    enabled=configured_catalogues()
    if not enabled:return {'status':'providers_not_configured'}
    from .worker_run056y import checkpoint
    policy,config=current()
    result={}
    for provider in sorted(enabled):
        checkpoint()
        if policy:
            try:
                actor=policy.actor
                if not actor or not (actor.is_active and actor.is_staff and actor.is_superuser):
                    from django.contrib.auth import get_user_model
                    actor=get_user_model().objects.filter(is_active=True,is_staff=True,is_superuser=True).order_by('pk').first()
                if actor is None:raise PermissionError('No active owner for provider verification')
                row=reconcile_provider_price(actor,provider,policy.pk)
                result[provider]={'state':row.state,'matches':row.state in ('confirmed','migration_requested') and not row.error_class}
            except (ValueError,PermissionError) as exc:
                result[provider]={'state':'review','matches':False,'error_class':type(exc).__name__}
                with transaction.atomic():
                    CampusBusinessSettings.current();business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
                    active,_=current()
                    if active and active.pk==policy.pk:
                        business.monthly_sales_enabled=False;business.save(update_fields=['monthly_sales_enabled'])
        else:
            try:observed=_read_catalogue(provider,config)
            except Exception as exc:result[provider]={'state':'review','matches':False,'error_class':type(exc).__name__[:100]}
            else:result[provider]={**observed,'state':'confirmed' if observed['matches'] else 'review'}
    if not policy:
        with transaction.atomic():
            CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
            active,latest=current()
            if active or catalogue_projection(latest)!=catalogue_projection(config) or configured_catalogues()!=enabled:
                return {'status':'superseded'}
            payload={'configuration_sha256':catalogue_projection(config),'providers':result}
            # Preserve changed observations; successful identical checks are
            # already recorded by the worker run receipt. Checkout always reads live.
            if payload!=default_catalogue_status():audit('default_catalogues_r34',payload)
    return result


@transaction.atomic
def sync_local_prices(policy_id):
    """Publish local checkout prices only after both independent provider readbacks match."""
    CampusBusinessSettings.current()
    business=CampusBusinessSettings.objects.select_for_update().get(pk=1)
    policy=BusinessPolicyM09.objects.select_for_update().get(pk=policy_id)
    changes={r.provider:r for r in ProviderPriceChangeM10.objects.select_for_update().filter(policy=policy)}
    from .business_rules_m09 import validate
    config=validate(policy.configuration)
    if not catalogue_rows_ready(changes,config):
        return {'activated':False,'reason':'Every configured or previously requested provider catalogue must be confirmed','providers':{k:v.state for k,v in changes.items()}}
    expected=(config['intro_price_kobo'],config['monthly_price_kobo'])
    for provider,row in changes.items():
        if (row.requested_intro_kobo,row.requested_monthly_kobo)!=expected:
            raise ValueError('Provider change versions differ')
    active,_=current()
    if not active or active.pk!=policy.pk:raise ValueError('Policy ceased to be effective during provider synchronization')
    before=(business.monthly_intro_price_ngn,business.monthly_price_ngn,business.monthly_sales_enabled,business.trial_days,business.offline_hours)
    business.monthly_intro_price_ngn=expected[0]//100
    business.monthly_price_ngn=expected[1]//100
    business.monthly_sales_enabled=bool(config['new_sales_enabled'])
    business.trial_days=config['trial_days']
    business.offline_hours=config['offline_hours']
    business.save(update_fields=['monthly_intro_price_ngn','monthly_price_ngn','monthly_sales_enabled','trial_days','offline_hours'])
    after=(business.monthly_intro_price_ngn,business.monthly_price_ngn,business.monthly_sales_enabled,business.trial_days,business.offline_hours)
    if before!=after:audit('provider_prices_activated_locally',{'policy':policy.pk,'intro_kobo':expected[0],'monthly_kobo':expected[1]})
    return {'activated':True,'policy_id':policy.pk,'providers':{k:v.state for k,v in changes.items()}}


def checkout_allowed(provider,amount_kobo=None,*,policy_snapshot=None,local=None,ignore_owner_switch=False):
    """Fail closed on partial provider writes; new prices activate only as a pair."""
    if provider not in ('google','paystack'):return False
    if not ignore_owner_switch:
        from .payment_control_r176 import allows
        if not allows(provider):return False
    policy,config=policy_snapshot if policy_snapshot is not None else current()
    business=local if local is not None else CampusBusinessSettings.objects.filter(pk=1).first()
    if not business or not business.monthly_sales_enabled or not config['new_sales_enabled']:return False
    if policy is None:
        observed=default_catalogue_status()
        if observed.get('configuration_sha256')==catalogue_projection(config) and any(not observed.get('providers',{}).get(p,{}).get('matches') for p in required_catalogues(observed.get('providers',{}))):return False
        if (business.monthly_intro_price_ngn*100,business.monthly_price_ngn*100)!=(config['intro_price_kobo'],config['monthly_price_kobo']):return False
        if amount_kobo is not None:
            allowed_amounts={config['monthly_price_kobo']}
            if config['intro_enabled']:allowed_amounts.add(config['intro_price_kobo'])
            if amount_kobo not in allowed_amounts:return False
        return True
    if not config['new_sales_enabled']:return False
    if (business.monthly_intro_price_ngn*100,business.monthly_price_ngn*100)!=(config['intro_price_kobo'],config['monthly_price_kobo']):
        return False
    rows={r.provider:r for r in ProviderPriceChangeM10.objects.filter(policy=policy)}
    if rows:
        if not catalogue_rows_ready(rows,config):return False
    if amount_kobo is not None:
        allowed_amounts={config['monthly_price_kobo']}
        if config['intro_enabled']:allowed_amounts.add(config['intro_price_kobo'])
        if amount_kobo not in allowed_amounts:return False
    return True


def migrate_google_legacy(actor,policy_id,cutoff,evidence_sha256,attested=False):
    """Durable intent before the external opt-in migration; no ambiguous replay."""
    _live_write_gate(actor)
    if attested is not True or cutoff is None or timezone.is_naive(cutoff) or cutoff>=timezone.now():
        raise ValueError('Explicit owner attestation and a historical cutoff are required')
    if not isinstance(evidence_sha256,str) or len(evidence_sha256)!=64:
        raise ValueError('Documented subscriber notice/consent evidence SHA-256 required')
    from cwic.finance055k import source_evidence
    from cwic.models import DomainEvent
    from cwic.services import record_event
    from .google_billing_m01 import publisher,GoogleUnavailable
    source_evidence(evidence_sha256)
    region_version=_regions_version()
    body={'regionalPriceMigrations':[{'regionCode':'NG','oldestAllowedPriceVersionTime':cutoff.isoformat().replace('+00:00','Z'),'priceIncreaseType':'PRICE_INCREASE_TYPE_OPT_IN'}],
          'regionsVersion':{'version':region_version}}
    identity={'policy':policy_id,'cutoff':cutoff.isoformat(),'notice_evidence_sha256':evidence_sha256,'body_sha256':_hash(body)}
    key=f'm10-google-legacy-migration:{policy_id}'
    # The outer transaction must not defer committing the external-operation intent.
    if any(not getattr(block,'_from_testcase',False) for block in transaction.get_connection().atomic_blocks):
        raise ValueError('Migration must run outside an enclosing transaction')
    CampusBusinessSettings.current()
    with transaction.atomic():
        CampusBusinessSettings.objects.select_for_update().get(pk=1)
        policy=BusinessPolicyM09.objects.get(pk=policy_id)
        active,_=current()
        if not active or active.pk!=policy.pk:raise ValueError('Only current effective policy may migrate legacy cohorts')
        change=ProviderPriceChangeM10.objects.select_for_update().get(policy=policy,provider='google',state__in=('confirmed','migration_requested'))
        existing=DomainEvent.objects.filter(key=key).first()
        if change.state=='migration_requested':
            old=change.after_snapshot.get('legacy_migration',{})
            if old.get('cutoff')!=identity['cutoff'] or old.get('notice_evidence_sha256')!=evidence_sha256:raise ValueError('Existing migration differs from reviewed request')
            return change
        if existing:raise ValueError('Earlier provider migration intent exists; never repeat it automatically')
        if DomainEvent.objects.filter(kind='business.google_legacy_migration_intent_r28',payload__body_sha256=identity['body_sha256']).exists():
            raise ValueError('An identical cohort migration was already requested; use provider console review')
        if ProviderPriceChangeM10.objects.filter(state='applying').exists() or BusinessPolicyM09.objects.filter(effective_at__gt=timezone.now()).exists():raise ValueError('Resolve pending catalogue or policy operation first')
        record_event(key=key,kind='business.google_legacy_migration_intent_r28',payload={**identity,'actor':str(actor.pk),'change':change.pk})
    with transaction.atomic():
        CampusBusinessSettings.objects.select_for_update().get(pk=1)
        change=ProviderPriceChangeM10.objects.select_for_update().get(pk=change.pk)
        active,_=current()
        if not active or active.pk!=policy_id or change.state!='confirmed':raise ValueError('Migration intent retained; policy changed before provider request')
        try:response=publisher('POST','/subscriptions/'+PRODUCT+'/basePlans/'+BASE_PLAN+':migratePrices',body)
        except GoogleUnavailable:raise ValueError('Provider migration result unknown; durable intent retained for review') from None
        change.state='migration_requested';change.provider_response_sha256=_hash(response);change.after_snapshot={**change.after_snapshot,'legacy_migration':{'region':'NG','cutoff':identity['cutoff'],'price_increase_type':'PRICE_INCREASE_TYPE_OPT_IN','notice_evidence_sha256':evidence_sha256}}
        change.save(update_fields=['state','after_snapshot','provider_response_sha256'])
        record_event(key=key+':requested',kind='business.google_legacy_migration_requested_r28',payload={'policy':policy_id,'change':change.pk,'response_sha256':change.provider_response_sha256,'consent_verified':False})
        audit('google_legacy_price_cohort_migration_requested',{'policy':policy.pk,'change':change.pk,'cutoff':identity['cutoff'],'evidence_sha256':evidence_sha256,'price_increase_type':'OPT_IN'})
    return change


def assert_checkout_current(provider,amount_kobo=None):
    """Live readback immediately before checkout; no provider drift is tolerated."""
    if provider not in ('google','paystack'):raise ValueError('Unknown checkout provider')
    policy,config=current()
    business=CampusBusinessSettings.current()
    if not business.monthly_sales_enabled or not checkout_allowed(provider,amount_kobo,policy_snapshot=(policy,config),local=business):
        raise ValueError('Current business policy or provider synchronization blocks new checkout')
    if settings.DEBUG:
        return {'policy_id':policy.pk if policy else None,'intro_price_kobo':config['intro_price_kobo'],
                'monthly_price_kobo':config['monthly_price_kobo'],'readback_sha256':_hash({'debug':True,'provider':provider,'prices':(config['intro_price_kobo'],config['monthly_price_kobo'])})}
    snapshots={}
    for name in sorted(configured_catalogues() | {provider}):
        try:
            if name=='google':
                from .google_billing_m01 import publisher
                product=publisher('GET','/subscriptions/'+PRODUCT)
                offer=publisher('GET','/subscriptions/'+PRODUCT+'/basePlans/'+BASE_PLAN+'/offers/'+INTRO_OFFER)
                result=google_prices(product,offer,config)
                snapshot={'product':product,'offer':offer}
            else:
                from .paystack_service import management_call
                from .paystack_live_m01 import configured
                code=getattr(settings,'CW_PAYSTACK_MONTHLY_LIVE_PLAN','')
                if not configured():raise ValueError('Paystack recurring plan unavailable')
                plan=management_call('GET','/plan/'+code)
                if plan.get('domain')!='live':raise ValueError('Live plan required')
                result=paystack_prices(plan,code,config)
                snapshot=plan
        except Exception as exc:
            raise ValueError('Live '+name+' price readback unavailable; checkout blocked ('+type(exc).__name__+')') from None
        if not result.get('matches'):raise ValueError('Live '+name+' catalogue differs from the confirmed business price; checkout blocked')
        snapshots[name]=_hash(snapshot)
    # The caller rechecks this exact policy under the shared settings lock.
    return {'policy_id':policy.pk if policy else None,'intro_price_kobo':config['intro_price_kobo'],
            'monthly_price_kobo':config['monthly_price_kobo'],'readback_sha256':_hash(snapshots)}


def provider_status(policy_id=None):
    policy,_=current()
    if policy_id:policy=BusinessPolicyM09.objects.filter(pk=policy_id).first()
    if not policy:return {'policy_id':None,'providers':default_catalogue_status().get('providers',{})}
    rows=ProviderPriceChangeM10.objects.filter(policy=policy)
    return {'policy_id':policy.pk,'providers':{r.provider:{'state':r.state,'readback_sha256':r.readback_sha256,'verified_at':r.verified_at.isoformat() if r.verified_at else None,'legacy_migration_requested':bool(r.after_snapshot.get('legacy_migration')),'error_class':r.error_class} for r in rows}}
