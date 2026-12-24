"""Strict provider catalogue readback; never treats a planned price as a charge."""
from .commerce_rules_m01 import PACKAGE,PRODUCT,BASE_PLAN,INTRO_OFFER,valid_plan
from .google_order_rules_m01 import money
from .business_rules_m09 import validate


def one(rows,field,value):
    if not isinstance(rows,list) or any(not isinstance(r,dict) for r in rows):raise ValueError('Invalid provider catalogue list')
    matches=[r for r in rows if r.get(field)==value]
    if len(matches)!=1:raise ValueError('Missing or ambiguous provider catalogue row')
    return matches[0]


def google_prices(product,offer,policy):
    p=validate(policy)
    if product.get('packageName')!=PACKAGE or product.get('productId')!=PRODUCT:raise ValueError('Product identity mismatch')
    base=one(product.get('basePlans'),'basePlanId',BASE_PLAN)
    if base.get('state')!='ACTIVE' or (base.get('autoRenewingBasePlanType') or {}).get('billingPeriodDuration')!='P1M':raise ValueError('Active monthly auto-renewing plan required')
    region=one(base.get('regionalConfigs'),'regionCode','NG')
    if region.get('newSubscriberAvailability') is not True:raise ValueError('Plan unavailable to new Nigeria subscribers')
    monthly=money(region.get('price'))
    if monthly<=0:raise ValueError('Positive provider price required')
    if any(offer.get(k)!=v for k,v in (('packageName',PACKAGE),('productId',PRODUCT),('basePlanId',BASE_PLAN),('offerId',INTRO_OFFER))):raise ValueError('Offer identity mismatch')
    intro=None;offer_active=offer.get('state')=='ACTIVE'
    if offer_active:
        phases=offer.get('phases');region=one(offer.get('regionalConfigs'),'regionCode','NG')
        if region.get('newSubscriberAvailability') is not True or not isinstance(phases,list) or len(phases)!=1 or phases[0].get('duration')!='P1M' or type(phases[0].get('recurrenceCount')) is not int or phases[0]['recurrenceCount']!=1:raise ValueError('Unsupported offer period or availability')
        intro=money(one(phases[0].get('regionalConfigs'),'regionCode','NG').get('price'))
        if intro<=0:raise ValueError('Positive explicit intro price required')
    elif offer.get('state') not in ('DRAFT','INACTIVE'):raise ValueError('Unknown offer state')
    return {'monthly_kobo':monthly,'intro_kobo':intro,'intro_active':offer_active,'matches':monthly==p['monthly_price_kobo'] and offer_active==p['intro_enabled'] and (not offer_active or intro==p['intro_price_kobo'])}


def paystack_prices(data,code,policy):
    p=validate(policy);amount=data.get('amount')
    if not valid_plan(data,code=code,amount=amount) or type(amount) is not int or amount<=0:raise ValueError('Invalid Nigeria monthly plan')
    return {'monthly_kobo':amount,'matches':amount==p['monthly_price_kobo'],'intro_provider_confirmed':False}
