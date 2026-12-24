"""Owner-reviewed provider catalogue inspection and emergency withdrawal of unsupported offers.
Only explicitly approved, finite-budget, single-paid-month offers have a local
checkout path; every other offer remains review-only.
"""
import re
import uuid
from .provider_prices_m10 import _live_write_gate,_hash
from .commerce_rules_m01 import PRODUCT,BASE_PLAN,INTRO_OFFER,PACKAGE
from .google_billing_m01 import publisher
from .business_m09 import owner


def path_for(offer):
    if not isinstance(offer,str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',offer) or offer==INTRO_OFFER:raise ValueError('Separate promotional offer ID required; introductory offer is managed in M10')
    return f'/subscriptions/{PRODUCT}/basePlans/{BASE_PLAN}/offers/{offer}'


def inspect(actor,offer):
    owner(actor);path=path_for(offer)
    from django.conf import settings
    if settings.DEBUG or not all(getattr(settings,n,False) for n in ('CW_OWNER_MFA_REQUIRED','CW_TRUST_REQUIRED','CWIC_CANDIDATE_ENABLED')):raise ValueError('Live provider catalogue unavailable')
    row=publisher('GET',path)
    if (row.get('packageName'),row.get('productId'),row.get('basePlanId'),row.get('offerId'))!=(PACKAGE,PRODUCT,BASE_PLAN,offer):raise ValueError('Provider offer identity mismatch')
    from .google_offer_review_rules_r44 import reviewed_offer_price
    try:
        phase=reviewed_offer_price(row,offer)
    except (ValueError,TypeError,KeyError):
        phase={'catalogue_price_kobo':None,'available_to_new_subscribers':False}
    from .google_promotion_r45 import enabled,CAMPAIGN
    from cwic.models import DomainEvent
    from django.utils import timezone
    from django.utils.dateparse import parse_datetime
    from .business_m09 import current
    approved=False
    if enabled() and phase['available_to_new_subscribers']:
        campaign=DomainEvent.objects.filter(key='google-promo-campaign:'+offer,kind=CAMPAIGN).first()
        policy,config=current()
        if campaign and policy:
            p=campaign.payload
            approved=bool(p['policy']==policy.pk and p['base_kobo']==config['monthly_price_kobo'] and p['catalogue_sha256']==_hash(row) and p['charged_kobo']==phase['catalogue_price_kobo'] and parse_datetime(p['starts_at'])<=timezone.now()<parse_datetime(p['ends_at']) and not DomainEvent.objects.filter(key=f'google-promo-paused:{campaign.pk}').exists())
    return {'offer':offer,'state':row.get('state'),'catalogue_sha256':_hash(row),'phases':row.get('phases',[]),**phase,'purchase_supported':approved,'checkout_still_requires_user_eligibility_and_budget':True}


def deactivate(actor,offer,expected,reason):
    """Persist intent before network mutation; reconcile ambiguous outcomes by GET only."""
    from django.db import transaction
    from cwic.models import DomainEvent
    from cwic.services import record_event
    from .commercial_collection_m15 import lock
    _live_write_gate(actor)
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=240:raise ValueError('Reason required')
    if transaction.get_connection().in_atomic_block:raise ValueError('Provider operation requires a durable independent transaction')
    # Common business lock prevents two concurrent requests from issuing POST for one offer.
    with transaction.atomic():
        lock()
        before=inspect(actor,offer)
        if before['catalogue_sha256']!=expected:raise ValueError('Provider catalogue changed; inspect again')
        if before['state'] not in ('ACTIVE','INACTIVE'):raise ValueError('Unexpected provider offer state')
        intents=list(DomainEvent.objects.filter(kind='business.play_promotion_deactivation_intent',payload__offer=offer).order_by('pk'))
        confirmed=set(DomainEvent.objects.filter(kind='business.play_promotion_deactivation_confirmed',payload__offer=offer).values_list('payload__operation',flat=True))
        pending=[e for e in intents if e.payload.get('operation') not in confirmed]
        if before['state']=='INACTIVE':
            # Readback is the authority even after a crash or timeout. No POST here.
            for e in pending:
                record_event(key='play-offer-confirmed:'+e.payload['operation'],kind='business.play_promotion_deactivation_confirmed',payload={'operation':e.payload['operation'],'offer':offer,'after_sha256':expected,'actor':str(actor.pk)})
            return before
        if pending:raise ValueError('Previous deactivation outcome unresolved; no automatic resend while offer is active')
        operation=uuid.uuid4().hex
        record_event(key='play-offer-intent:'+operation,kind='business.play_promotion_deactivation_intent',payload={'operation':operation,'offer':offer,'before_sha256':expected,'actor':str(actor.pk),'reason':reason.strip()})
    publisher('POST',path_for(offer)+':deactivate',{})
    after=inspect(actor,offer)
    if after['state']!='INACTIVE':raise ValueError('Provider readback not confirmed; review intent before retry')
    # A concurrent readback may have already confirmed this operation; do not overwrite it.
    with transaction.atomic():
        lock()
        if not DomainEvent.objects.filter(kind='business.play_promotion_deactivation_confirmed',payload__operation=operation,payload__offer=offer).exists():
            record_event(key='play-offer-confirmed:'+operation,kind='business.play_promotion_deactivation_confirmed',payload={'operation':operation,'offer':offer,'after_sha256':after['catalogue_sha256'],'actor':str(actor.pk)})
    return after
