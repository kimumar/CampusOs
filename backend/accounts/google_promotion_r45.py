"""Durable Google Play promotional quote, budget, funded order and discount journals.
All writes use the existing CampusBusinessSettings serialization lock. Campaign
and quote terms are immutable DomainEvents; this does not repurpose Paystack's
campaign tables or create a competing monthly subscription pricing authority.
"""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from cwic.models import DomainEvent,JournalEntry
from cwic.services import record_event,post_journal
from .models import CampusBusinessSettings,GooglePurchaseReservationM01,GoogleOrderM01,CommerceReceiptM01,GoogleSettlementAllocationM01
from .business_m09 import owner,current
from .google_promotion_rules_r45 import offer_id,catalogue_price,amounts,capacity,refund_target
from .financial_evidence_rules_r37 import exact_journal
from .provider_prices_m10 import _hash
from .commerce_rules_m01 import INTRO_OFFER

CAMPAIGN='business.google_promotion_campaign_r45'
QUOTE='business.google_promotion_quote_r45'
FUNDED='business.google_promotion_funded_r45'
DISCOUNT='finance.google_promotion_discount_r45'
REVERSED='finance.google_promotion_reversal_r45'


def enabled():
    return bool(not settings.DEBUG and getattr(settings,'CW_GOOGLE_PROMOTIONS_ENABLED',False) and getattr(settings,'CW_GOOGLE_SETTLEMENT_ENABLED',False) and getattr(settings,'CW_M14_FINANCIAL_CORE_ENABLED',False) and getattr(settings,'CW_OWNER_MFA_REQUIRED',False) and getattr(settings,'CW_TRUST_REQUIRED',False) and getattr(settings,'CWIC_CANDIDATE_ENABLED',False))


def _lock():
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)


def _catalogue(offer):
    from .google_billing_m01 import publisher
    from .google_promotions_m15_r12 import path_for
    row=publisher('GET',path_for(offer))
    return row,catalogue_price(row,offer),_hash(row)


@transaction.atomic
def approve(actor,offer,expected,*,budget,maximum,per_user,starts_at,ends_at,reason):
    owner(actor);_lock()
    if not enabled():raise ValueError('Google promotion operations disabled')
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Owner approval reason required')
    if starts_at is None or ends_at is None or timezone.is_naive(starts_at) or timezone.is_naive(ends_at) or starts_at>=ends_at or ends_at<=timezone.now():raise ValueError('Valid Google promotion window required')
    policy,p=current()
    if policy is None:raise ValueError('Publish the authoritative business policy first')
    row,charge,readback=_catalogue(offer)
    if readback!=expected:raise ValueError('Google offer catalogue changed; inspect again')
    if row.get('startTime') and parse_datetime(row['startTime'])>starts_at or row.get('endTime') and parse_datetime(row['endTime'])<ends_at:
        raise ValueError('Approved window exceeds Google offer availability')
    discount=amounts(p['monthly_price_kobo'],charge,budget,maximum,per_user)
    payload={'offer':offer,'policy':policy.pk,'base_kobo':p['monthly_price_kobo'],'charged_kobo':charge,'discount_kobo':discount,'budget_kobo':budget,'max_redemptions':maximum,'max_per_user':per_user,'starts_at':starts_at.isoformat(),'ends_at':ends_at.isoformat(),'catalogue_sha256':readback,'actor':str(actor.pk),'reason':reason.strip()}
    return record_event(key='google-promo-campaign:'+offer,kind=CAMPAIGN,payload=payload)


@transaction.atomic
def pause(actor,offer,reason):
    owner(actor);_lock();offer_id(offer)
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=240:raise ValueError('Reason required')
    campaign=DomainEvent.objects.get(key='google-promo-campaign:'+offer,kind=CAMPAIGN)
    # Irreversible local retirement of this offer ID; preserves prior quotes.
    return record_event(key=f'google-promo-paused:{campaign.pk}',kind='business.google_promotion_paused_r45',payload={'campaign':campaign.pk,'actor':str(actor.pk),'reason':reason.strip()})


def _no_attribution(user):
    from .models import StudentReferralAttribution,ReferralAttribution,ReferralPolicyBindingM13
    return not (StudentReferralAttribution.objects.filter(user=user).exists() or ReferralAttribution.objects.filter(user=user).exists() or ReferralPolicyBindingM13.objects.filter(attribution__user_id=user.pk).exists())


def _funded(quote):
    event=DomainEvent.objects.filter(key=f'google-promo-funded:{quote.payload["reservation"]}',kind=FUNDED).first()
    if event is None:return None
    order=GoogleOrderM01.objects.select_related('purchase__receipt').get(pk=event.payload['order'])
    reservation=GooglePurchaseReservationM01.objects.get(pk=quote.payload['reservation'])
    if order.purchase.receipt.sandbox or order.purchase.receipt.provider!='google' or order.purchase.receipt.user_id!=reservation.user_id or order.intro or order.service_start<reservation.created_at:
        raise ValueError('Invalid Google promotion funded period or owner')
    if event.payload!={'reservation':quote.payload['reservation'],'quote':quote.pk,'order':order.pk,'order_id':order.order_id,'purchase':order.purchase_id,'amount_kobo':order.amount_kobo} or order.amount_kobo!=quote.payload['charged_kobo'] or order.purchase.receipt.reference!=reservation.purchase_digest:
        raise ValueError('Google promotion funded order identity conflict')
    return order


def _discount_posted(order,quote,allocation):
    event=DomainEvent.objects.get(key=f'google-promo-discount:{order.pk}',kind=DISCOUNT)
    amount=quote.payload['discount_kobo'];journal=JournalEntry.objects.get(pk=event.payload['journal'])
    if event.payload!={'order':order.pk,'quote':quote.pk,'allocation':allocation.pk,'discount_kobo':amount,'journal':journal.pk} or journal.reference!=f'google-promo-discount:{order.pk}' or journal.occurred_at!=allocation.movement.statement.occurred_at:
        raise ValueError('Google promotion discount evidence conflict')
    exact_journal(journal.lines.values_list('account','debit_kobo','credit_kobo'),[('subscription_discount_expense',amount,0),('subscription_revenue',0,amount)])
    return journal


def _reversed(order,quote):
    from .google_refund_accounting_r37 import KIND,_prior
    events=list(DomainEvent.objects.filter(kind=REVERSED,payload__order=order.pk).order_by('pk')[:501])
    if len(events)>500:raise ValueError('Google promotion refund history exceeds bound')
    if JournalEntry.objects.filter(reference__startswith=f'google-promo-refund:{order.pk}:').count()!=len(events):raise ValueError('Unlinked Google promotion reversal journal')
    if not events:
        from .google_itemised_settlement_r46 import has_itemised,history
        if has_itemised(order):
            prior,_,_,_=history(order)
            if prior is None:raise ValueError('Missing itemised promotion history')
            return refund_target(quote.payload,prior['refund_kobo'],0)[1]
        return 0
    allocation=GoogleSettlementAllocationM01.objects.select_related('movement__statement').get(order=order)
    _discount_posted(order,quote,allocation);_prior(order,allocation)
    prior=0
    for event in events:
        p=event.payload;principal=DomainEvent.objects.get(pk=p['principal_event'],kind=KIND)
        delta,target=refund_target(quote.payload,principal.payload['cumulative_kobo'],prior)
        journal=JournalEntry.objects.get(pk=p['journal'])
        if principal.payload['order']!=order.pk or not delta or p!={'order':order.pk,'quote':quote.pk,'principal_event':principal.pk,'prior_kobo':prior,'target_kobo':target,'journal':journal.pk} or event.key!=f'google-promo-refund:{order.pk}:{target}' or journal.reference!=event.key:
            raise ValueError('Google promotion refund identity conflict')
        exact_journal(journal.lines.values_list('account','debit_kobo','credit_kobo'),[('subscription_revenue',delta,0),('subscription_discount_expense',0,delta)])
        prior=target
    return prior


def _uses(campaign):
    rows=list(DomainEvent.objects.filter(kind=QUOTE,payload__campaign=campaign.pk).order_by('pk')[:10001])
    if len(rows)>10000:raise ValueError('Google promotion quote capacity exceeded')
    for quote in rows:
        q=quote.payload;reservation=GooglePurchaseReservationM01.objects.get(pk=q['reservation'])
        if q['offer']!=campaign.payload['offer'] or reservation.offer!=q['offer'] or reservation.policy_id!=q['policy'] or str(reservation.user_id)!=q['user'] or q['discount_kobo']!=campaign.payload['discount_kobo']:
            raise ValueError('Google promotion reservation identity conflict')
        if quote_for(reservation).pk!=quote.pk:raise ValueError('Google promotion quote inventory mismatch')
        funded=_funded(quote)
        if reservation.state=='cancelled':
            if funded or not reservation.purchase_digest or not CommerceReceiptM01.objects.filter(provider='google',reference=reservation.purchase_digest,user_id=reservation.user_id,sandbox=False,state='SUBSCRIPTION_STATE_PENDING_PURCHASE_CANCELED').exists():
                raise ValueError('Google promotion cancellation evidence missing')
            cost=0
        elif reservation.state=='consumed':
            if funded is None:raise ValueError('Consumed Google promotion has no funded order')
            cost=q['discount_kobo']-_reversed(funded,quote)
        elif reservation.state=='open':
            if funded is not None:raise ValueError('Open Google promotion has a funded order')
            cost=q['discount_kobo']
        else:raise ValueError('Unknown Google promotion reservation state')
        yield q['user'],reservation.state,cost


def available(user,policy,config):
    if not enabled() or policy is None or not _no_attribution(user):return None
    now=timezone.now()
    rows=list(DomainEvent.objects.filter(kind=CAMPAIGN,payload__policy=policy.pk).order_by('pk')[:101])
    if len(rows)>100:raise ValueError('Too many Google promotion campaigns for policy')
    for row in rows:
        p=row.payload
        if p['base_kobo']!=config['monthly_price_kobo'] or not parse_datetime(p['starts_at'])<=now<parse_datetime(p['ends_at']) or DomainEvent.objects.filter(key=f'google-promo-paused:{row.pk}').exists():continue
        if capacity(p,list(_uses(row)),str(user.pk)):return row
    return None


def readback(campaign):
    _,charge,digest=_catalogue(campaign.payload['offer'])
    if charge!=campaign.payload['charged_kobo'] or digest!=campaign.payload['catalogue_sha256']:
        raise ValueError('Google promotion catalogue changed after approval')
    return digest


def reserve_quote(reservation,campaign,readback_sha256):
    p=campaign.payload
    if reservation.offer!=p['offer'] or reservation.policy_id!=p['policy'] or reservation.monthly_price_kobo!=p['base_kobo'] or readback_sha256!=p['catalogue_sha256']:
        raise ValueError('Google promotion reservation conflict')
    if not capacity(p,list(_uses(campaign)),str(reservation.user_id)):raise ValueError('Google promotion budget exhausted')
    return record_event(key=f'google-promo-quote:{reservation.pk}',kind=QUOTE,payload={'reservation':reservation.pk,'user':str(reservation.user_id),'campaign':campaign.pk,'offer':p['offer'],'policy':p['policy'],'base_kobo':p['base_kobo'],'charged_kobo':p['charged_kobo'],'discount_kobo':p['discount_kobo'],'catalogue_sha256':readback_sha256})


def quote_for(reservation):
    if reservation is None or reservation.offer in ('',INTRO_OFFER):return None
    event=DomainEvent.objects.get(key=f'google-promo-quote:{reservation.pk}',kind=QUOTE)
    p=event.payload
    campaign=DomainEvent.objects.get(pk=p['campaign'],kind=CAMPAIGN)
    if p!={'reservation':reservation.pk,'user':str(reservation.user_id),'campaign':campaign.pk,'offer':reservation.offer,'policy':reservation.policy_id,'base_kobo':reservation.monthly_price_kobo,'charged_kobo':campaign.payload['charged_kobo'],'discount_kobo':campaign.payload['discount_kobo'],'catalogue_sha256':campaign.payload['catalogue_sha256']} or reservation.offer!=campaign.payload['offer'] or reservation.policy_id!=campaign.payload['policy'] or reservation.monthly_price_kobo!=campaign.payload['base_kobo']:
        raise ValueError('Google promotion frozen quote conflict')
    return event


def funded_for(order):
    events=list(DomainEvent.objects.filter(kind=FUNDED,payload__order=order.pk)[:2])
    if not events:return None
    if len(events)!=1:raise ValueError('Duplicate Google promotion funded evidence')
    event=events[0]
    quote=DomainEvent.objects.get(pk=event.payload['quote'],kind=QUOTE)
    reservation=GooglePurchaseReservationM01.objects.get(pk=quote.payload['reservation'])
    if quote_for(reservation).pk!=quote.pk or _funded(quote).pk!=order.pk:raise ValueError('Google promotion order proof invalid')
    return quote


def bind_order(order,reservation,quote):
    if order.amount_kobo!=quote.payload['charged_kobo'] or order.service_start<reservation.created_at or order.purchase.receipt.user_id!=reservation.user_id or order.intro or order.state not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED','PENDING_REFUND'):
        raise ValueError('Google promotion paid order mismatch')
    return record_event(key=f'google-promo-funded:{reservation.pk}',kind=FUNDED,payload={'reservation':reservation.pk,'quote':quote.pk,'order':order.pk,'order_id':order.order_id,'purchase':order.purchase_id,'amount_kobo':order.amount_kobo})


def settle_discount(order,allocation):
    quote=funded_for(order)
    if quote is None:return
    existing=DomainEvent.objects.filter(key=f'google-promo-discount:{order.pk}').first()
    if existing:
        _discount_posted(order,quote,allocation);return
    discount=quote.payload['discount_kobo']
    journal=post_journal(reference=f'google-promo-discount:{order.pk}',occurred_at=allocation.movement.statement.occurred_at,description='Google Play promotional discount gross-up',lines=[('subscription_discount_expense',discount,0),('subscription_revenue',0,discount)])
    record_event(key=f'google-promo-discount:{order.pk}',kind=DISCOUNT,payload={'order':order.pk,'quote':quote.pk,'allocation':allocation.pk,'discount_kobo':discount,'journal':journal.pk})


def verify_discount(order,allocation):
    quote=funded_for(order)
    if quote is None:return
    from .google_refund_accounting_r37 import _prior
    _discount_posted(order,quote,allocation)
    cumulative,_=_prior(order,allocation)
    prior=_reversed(order,quote)
    if refund_target(quote.payload,cumulative,prior)[0]:raise ValueError('Google promotion discount reversal incomplete')


def reconcile_discount(order,allocation):
    quote=funded_for(order)
    if quote is None:return
    from .google_refund_accounting_r37 import KIND,_prior
    _discount_posted(order,quote,allocation)
    cumulative,_=_prior(order,allocation)
    prior=_reversed(order,quote);delta,target=refund_target(quote.payload,cumulative,prior)
    if not delta:return
    principal=DomainEvent.objects.get(key=f'm14-google-refund:{order.pk}:{cumulative}',kind=KIND)
    key=f'google-promo-refund:{order.pk}:{target}'
    journal=post_journal(reference=key,occurred_at=timezone.now(),description='Google Play promotional discount refund reversal',lines=[('subscription_revenue',delta,0),('subscription_discount_expense',0,delta)])
    record_event(key=key,kind=REVERSED,payload={'order':order.pk,'quote':quote.pk,'principal_event':principal.pk,'prior_kobo':prior,'target_kobo':target,'journal':journal.pk})
