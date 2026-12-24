"""Pure cohort authorization. Provider readback is not a new checkout quote."""
from .google_order_rules_m01 import money

FUNDED_STATES=('PROCESSED','PARTIALLY_REFUNDED','REFUNDED','PENDING_REFUND')


def renewal_basis(order, subscription, *, previous_end, prior_amount, approved_monthly):
    """Only latest successful base-phase order of a verified existing purchase.

    An applied change must match the approved monthly policy and actual recurring
    provider amount. Pending/confirmed-but-not-applied changes never authorize
    different charges. Existing accepted cohort amounts remain valid.
    """
    amount = order['amount_kobo']
    if (order.get('state') not in FUNDED_STATES or order['intro'] or type(amount) is not int or amount <= 0 or
            type(prior_amount) is not int or prior_amount <= 0 or
            order['service_start'] < previous_end or
            order['service_end'] <= order['service_start']):
        raise ValueError('Renewal period or cohort identity conflict')
    lines = subscription.get('lineItems')
    if not isinstance(lines, list) or len(lines) != 1 or not isinstance(lines[0],dict):
        raise ValueError('One verified subscription line required')
    plan = lines[0].get('autoRenewingPlan')
    if not isinstance(plan,dict):raise ValueError('Verified auto-renewing plan required')
    change = plan.get('priceChangeDetails') or {}
    if not isinstance(change,dict):raise ValueError('Invalid price change evidence')
    if amount == prior_amount:
        if change.get('priceChangeState')=='APPLIED' and money(change.get('newPrice'))!=amount:
            raise ValueError('Paid price conflicts with applied cohort change')
        return 'frozen_cohort'
    if (amount != approved_monthly or change.get('priceChangeState') != 'APPLIED' or
            change.get('priceChangeMode') not in ('PRICE_DECREASE', 'PRICE_INCREASE') or
            (change.get('priceChangeMode') == 'PRICE_DECREASE') != (amount < prior_amount) or
            change.get('expectedNewPriceChargeTime') or
            money(change.get('newPrice')) != amount or money(plan.get('recurringPrice')) != amount):
        raise ValueError('Applied subscriber price change evidence required')
    return 'applied_cohort_change'
