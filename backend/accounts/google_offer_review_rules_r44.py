"""Read-only promotion catalogue evidence for a single paid monthly phase."""
from .google_order_rules_m01 import money
from .provider_prices_m10_rules import one
from .commerce_rules_m01 import PACKAGE, PRODUCT, BASE_PLAN, INTRO_OFFER


def reviewed_offer_price(row, offer):
    if not isinstance(row, dict) or offer == INTRO_OFFER or not offer:
        raise ValueError('Separate promotion catalogue required')
    if (row.get('packageName'), row.get('productId'), row.get('basePlanId'), row.get('offerId')) != (PACKAGE, PRODUCT, BASE_PLAN, offer):
        raise ValueError('Provider promotion identity mismatch')
    if row.get('state') not in ('ACTIVE', 'INACTIVE', 'DRAFT'):
        raise ValueError('Unknown offer catalogue state')
    phases = row.get('phases')
    if not isinstance(phases, list) or len(phases) != 1 or not isinstance(phases[0], dict):
        raise ValueError('Single monthly promotional phase required')
    phase = phases[0]
    if phase.get('duration') != 'P1M' or type(phase.get('recurrenceCount')) is not int or phase['recurrenceCount'] != 1:
        raise ValueError('Unsupported promotional duration')
    region = one(phase.get('regionalConfigs'), 'regionCode', 'NG')
    if any(k in region for k in ('free', 'relativeDiscount', 'absoluteDiscount')):
        raise ValueError('Explicit NGN promotional price required')
    amount = money(region.get('price'))
    if amount <= 0:
        raise ValueError('Positive paid promotion required')
    availability = one(row.get('regionalConfigs'), 'regionCode', 'NG')
    return {'catalogue_price_kobo': amount, 'available_to_new_subscribers': row['state'] == 'ACTIVE' and availability.get('newSubscriberAvailability') is True}
