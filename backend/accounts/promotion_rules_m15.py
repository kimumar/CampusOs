"""Pure, integer-kobo promotion budget and refund rules."""
MINIMUM_CHARGE_KOBO=10000

def discount_quote(base_kobo,discount_bps=0,fixed_discount_kobo=0,budget_remaining_kobo=None):
    for value in (base_kobo,discount_bps,fixed_discount_kobo):
        if type(value) is not int:raise ValueError('Integer promotion values required')
    if base_kobo<MINIMUM_CHARGE_KOBO+100 or not 0<=discount_bps<=10000 or fixed_discount_kobo<0:
        raise ValueError('Invalid promotion amount')
    if bool(discount_bps)==bool(fixed_discount_kobo):raise ValueError('Specify exactly one discount method')
    raw=base_kobo*discount_bps//10000 if discount_bps else fixed_discount_kobo
    discount=(raw//100)*100
    charged=base_kobo-discount
    if discount<=0 or charged<MINIMUM_CHARGE_KOBO:raise ValueError('Promotion leaves an invalid or uneconomic charge')
    if budget_remaining_kobo is not None and (type(budget_remaining_kobo) is not int or discount>budget_remaining_kobo):
        raise ValueError('Promotion budget is insufficient')
    return {'base_amount_kobo':base_kobo,'discount_kobo':discount,'charged_amount_kobo':charged}


def refund_credit(base_kobo,discount_kobo,refunded_kobo,already_reversed_kobo):
    for value in (base_kobo,discount_kobo,refunded_kobo,already_reversed_kobo):
        if type(value) is not int or value<0:raise ValueError('Invalid promotion refund values')
    if base_kobo<=0 or discount_kobo>=base_kobo or already_reversed_kobo>discount_kobo:
        raise ValueError('Invalid promotion refund basis')
    target=discount_kobo*min(base_kobo,refunded_kobo)//base_kobo
    return max(0,target-already_reversed_kobo),target


def charged_refund_credit(base_kobo, discount_kobo, charged_kobo, refunded_kobo, already_reversed_kobo):
    """Cash refunds are denominated in cash charged, not undiscounted list price."""
    values=(base_kobo,discount_kobo,charged_kobo,refunded_kobo,already_reversed_kobo)
    if any(type(v) is not int or v<0 for v in values) or charged_kobo<=0 or discount_kobo<=0 or base_kobo!=charged_kobo+discount_kobo or refunded_kobo>charged_kobo or already_reversed_kobo>discount_kobo:
        raise ValueError('Invalid exact promotional cash refund evidence')
    target=discount_kobo*refunded_kobo//charged_kobo
    if already_reversed_kobo>target:raise ValueError('Prior refund reversal exceeds verified cumulative refund')
    return target-already_reversed_kobo,target


def reservation_matches(quote, *, campaign_id, policy_id, code, base, discount, charged, provider='paystack_web'):
    return quote=={'campaign_id':campaign_id,'code':code,'base_amount_kobo':base,'discount_kobo':discount,'charged_amount_kobo':charged,'provider':provider,'policy_id':policy_id}
