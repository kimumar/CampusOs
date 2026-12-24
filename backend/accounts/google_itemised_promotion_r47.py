"""Promotion accounting extensions; exact funded quote, no extra bank movement."""
from .google_promotion_rules_r45 import refund_target


def discount_lines(quote, previous, current):
    if quote is None:
        return [], 0
    discount = quote['discount_kobo']
    if current['gross_kobo'] != quote['charged_kobo'] or discount <= 0:
        raise ValueError('Frozen promotion charge conflict')
    prior = refund_target(quote, previous['refund_kobo'], 0)[1] if previous else 0
    delta, target = refund_target(quote, current['refund_kobo'], prior)
    lines = []
    if previous is None:
        lines.extend([('subscription_discount_expense',discount,0),('subscription_revenue',0,discount)])
    if delta:
        lines.extend([('subscription_revenue',delta,0),('subscription_discount_expense',0,delta)])
    return lines, target
