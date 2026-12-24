"""Provider-fetched Google order evidence; never infer fees, prices or settlements."""
import hmac,re
from .commerce_rules_m01 import PRODUCT,BASE_PLAN,INTRO_OFFER,token_digest
from .paystack_live_rules_m01 import aware


def money(value):
    if not isinstance(value,dict) or value.get('currencyCode')!='NGN':raise ValueError('NGN order required')
    units=value.get('units','0');nanos=value.get('nanos',0)
    if not isinstance(units,str) or not re.fullmatch(r'\d{1,12}',units) or type(nanos) is not int or not 0<=nanos<1000000000 or nanos%10000000:raise ValueError('Invalid kobo precision')
    return int(units)*100+nanos//10000000


def parse_order(data,*,order_id,digest,expected_intro_kobo=30000,expected_monthly_kobo=100000,review_offer=None,review_price_kobo=None):
    """Strict priced evidence; defaults are the approved historical launch prices."""
    if review_offer is None and any(type(x) is not int or x<=0 for x in (expected_intro_kobo,expected_monthly_kobo)):
        raise ValueError('Explicit positive expected prices required')
    return _parse_order(data,order_id=order_id,digest=digest,expected_intro_kobo=expected_intro_kobo,expected_monthly_kobo=expected_monthly_kobo,review_offer=review_offer,review_price_kobo=review_price_kobo)


def observe_order(data,*,order_id,digest,promotion_offer=None,allow_proration=False):
    """Unpriced observation only; callers must independently authorize amount before persistence."""
    return _parse_order(data,order_id=order_id,digest=digest,promotion_offer=promotion_offer,allow_proration=allow_proration)


def assert_frozen_price(order, *, recorded=None, quote=None):
    amount=order['amount_kobo']; intro=order['intro']
    if recorded is not None:
        if recorded.amount_kobo!=amount or recorded.intro!=intro:
            raise ValueError('Historical order price identity mismatch')
        return
    if quote is None or amount!=(quote.intro_price_kobo if intro else quote.monthly_price_kobo) or (intro and quote.offer!=INTRO_OFFER):
        raise ValueError('Order price lacks an exact frozen purchase quote')


def _parse_order(data,*,order_id,digest,expected_intro_kobo=None,expected_monthly_kobo=None,review_offer=None,review_price_kobo=None,promotion_offer=None,allow_proration=False):
    if not isinstance(data,dict) or not isinstance(order_id,str) or not re.fullmatch(r'GPA\.[A-Za-z0-9.\-]{1,100}',order_id) or data.get('orderId')!=order_id or not hmac.compare_digest(token_digest(data.get('purchaseToken')),digest):raise ValueError('Google order ownership mismatch')
    lines=data.get('lineItems')
    if not isinstance(lines,list) or len(lines)!=1 or not isinstance(lines[0],dict):raise ValueError('Unexpected order line items')
    line=lines[0];details=line.get('subscriptionDetails') or {}
    if not isinstance(details,dict):raise ValueError('Invalid subscription details')
    if review_offer is not None and (not isinstance(review_offer,str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',review_offer) or review_offer==INTRO_OFFER or type(review_price_kobo) is not int or review_price_kobo<=0):raise ValueError('Explicit reviewed offer and amount required')
    allowed=(review_offer,) if review_offer is not None else ((None,'',promotion_offer) if promotion_offer is not None else (None,'',INTRO_OFFER))
    if line.get('productId')!=PRODUCT or details.get('basePlanId')!=BASE_PLAN or details.get('offerId') not in allowed:raise ValueError('Unexpected order plan')
    phase=details.get('offerPhaseDetails') or {}
    if not isinstance(phase,dict):raise ValueError('Invalid pricing phase')
    if phase:
        if set(phase)=={'introductoryPriceDetails'}:intro=True
        elif set(phase)=={'baseDetails'}:intro=False
        elif set(phase)=={'prorationPeriodDetails'} and allow_proration and review_offer is None and isinstance(phase['prorationPeriodDetails'],dict):intro=False
        elif set(phase)=={'prorationPeriodDetails'}:raise ValueError('Proration not approved')
        else:raise ValueError('Unsupported order pricing phase')
    elif details.get('offerPhase') in ('INTRODUCTORY','BASE'):intro=details['offerPhase']=='INTRODUCTORY'
    else:raise ValueError('Unknown pricing phase')
    if intro and details.get('offerId')!=INTRO_OFFER and review_offer is None:raise ValueError('Introductory offer mismatch')
    if review_offer is not None and not intro:raise ValueError('Only a reviewed discounted phase is supported in the review path')
    gross=money(data.get('total'));tax=money(data.get('tax',line.get('tax',{'currencyCode':'NGN'})));net=money(data['developerRevenueInBuyerCurrency']) if 'developerRevenueInBuyerCurrency' in data else None
    expected=review_price_kobo if review_offer is not None else (expected_intro_kobo if intro else expected_monthly_kobo)
    if gross<=0 or (expected is not None and gross!=expected) or tax>gross or (net is not None and net>gross):raise ValueError('Unexpected order amount')
    state=data.get('state')
    if state not in ('PENDING','PROCESSED','CANCELED','PENDING_REFUND','PARTIALLY_REFUNDED','REFUNDED'):raise ValueError('Unknown order state')
    from .google_refund_rules_r44 import refund_principal
    history=data.get('orderHistory',{})
    refund=refund_principal(history,state,gross,money)
    start=aware(details.get('servicePeriodStartTime'));end=aware(details.get('servicePeriodEndTime'))
    if end<=start:raise ValueError('Invalid funded period')
    result=dict(amount_kobo=gross,tax_kobo=tax,developer_net_kobo=net,refund_kobo=refund,state=state,intro=intro,service_start=start,service_end=end,event_at=aware(data.get('lastEventTime')))
    from .google_tax_evidence_r45 import tax_breakdown
    tax_breakdown(data,result)
    return result


def observe_promotion_order(data,*,order_id,digest,quote):
    """Separate the paid discounted phase from an ordinary recurring charge."""
    if not isinstance(data,dict) or not isinstance(data.get('lineItems'),list) or len(data['lineItems'])!=1 or not isinstance(data['lineItems'][0],dict) or not isinstance(data['lineItems'][0].get('subscriptionDetails'),dict):raise ValueError('Invalid promotional order line')
    line=data['lineItems'][0];details=line['subscriptionDetails']
    phase=details.get('offerPhaseDetails') or {}
    discounted=(set(phase)=={'introductoryPriceDetails'} if phase else details.get('offerPhase')=='INTRODUCTORY')
    if discounted:
        result=parse_order(data,order_id=order_id,digest=digest,review_offer=quote['offer'],review_price_kobo=quote['charged_kobo'])
        result['intro']=False # never grant the ordinary first-month introductory reward
        return result,True
    return observe_order(data,order_id=order_id,digest=digest,promotion_offer=quote['offer']),False
