"""Google-only, single paid monthly developer-determined promotion invariants."""
import re
from .commerce_rules_m01 import INTRO_OFFER
from .google_offer_review_rules_r44 import reviewed_offer_price
from .promotion_rules_m15 import charged_refund_credit, MINIMUM_CHARGE_KOBO


def offer_id(value):
    # Reservation.offer is a pre-existing 40-character database column.
    if not isinstance(value,str) or value==INTRO_OFFER or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,39}',value):
        raise ValueError('Separate Google promotion offer ID required')
    return value


def catalogue_price(row,offer):
    offer_id(offer)
    result=reviewed_offer_price(row,offer)
    if row.get('targeting',{})!={} or not result['available_to_new_subscribers']:
        raise ValueError('Active developer-determined Google offer required')
    if any(r.get('regionCode')!='NG' and r.get('newSubscriberAvailability') is True for r in row.get('regionalConfigs',[])):
        raise ValueError('Google promotion must be restricted to supported NG checkout')
    other=row.get('otherRegionsConfig') or {}
    if not isinstance(other,dict) or other.get('newSubscriberAvailability') is True:
        raise ValueError('Unsupported region expansion')
    return result['catalogue_price_kobo']


def amounts(base,charged,budget,maximum,per_user):
    if any(type(v) is not int for v in (base,charged,budget,maximum,per_user)):
        raise ValueError('Exact integer promotion parameters required')
    # Same paid-month/minimum charge and whole-naira economics as existing M15.
    if not MINIMUM_CHARGE_KOBO<=charged<base<=10**9 or charged%100 or base%100 or not 1<=per_user<=10 or not per_user<=maximum<=10000 or not base-charged<=budget<=10**12:
        raise ValueError('Invalid Google promotion budget or price')
    return base-charged


def capacity(campaign, used, user_id):
    """Each item: (user, reservation state, budget charge). Terminal refunds
    retain the use count; only a verified cancellation frees a use slot.
    """
    seen=0;by_user=0;cost=0
    for user,state,charge in used:
        if state not in ('open','consumed','cancelled') or type(charge) is not int or not 0<=charge<=campaign['discount_kobo']:
            raise ValueError('Invalid Google promotion reservation state')
        if state=='cancelled':
            if charge:raise ValueError('Cancelled Google reservation cannot consume discount')
            continue
        seen+=1;by_user+=int(user==user_id);cost+=charge
    if cost>campaign['budget_kobo'] or seen>campaign['max_redemptions']:
        raise ValueError('Google promotion budget or capacity inconsistent')
    return (seen<campaign['max_redemptions'] and by_user<campaign['max_per_user'] and
            cost+campaign['discount_kobo']<=campaign['budget_kobo'])


def refund_target(quote,cumulative,already):
    return charged_refund_credit(quote['base_kobo'],quote['discount_kobo'],quote['charged_kobo'],cumulative,already)


def checkout_identity(status):
    return {k:status.get(k) for k in ('offer','offer_price_kobo','promotion_campaign_id','intro_price_kobo','monthly_price_kobo')}
