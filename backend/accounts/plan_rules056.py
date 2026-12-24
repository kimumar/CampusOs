"""Stable product identifiers and calendar durations; retirement affects new sales only."""
from types import MappingProxyType
from dataclasses import dataclass

@dataclass(frozen=True)
class Plan:
    key: str
    label: str
    months: int
    primary: bool

PLANS = MappingProxyType({'monthly':Plan('monthly','Monthly',1,True), 'quarterly':Plan('quarterly','Quarterly',3,False)})

def availability(config):
    # Quarterly remains in PLANS only to validate and honour historical payments.
    # New quarterly purchases are retired; only the monthly plan is offered.
    return {'monthly': bool(getattr(config, 'monthly_sales_enabled', True)), 'quarterly': False}

def catalogue(config, *, intro_eligible=False):
    flags=availability(config)
    return [{'key':p.key,'label':p.label,'months':p.months,'primary':p.primary,'enabled':flags[p.key], 'price_ngn':new_sale_price(config,p.key,intro_eligible=intro_eligible, require_available=False) if p.key=='monthly' else getattr(config,p.key+'_price_ngn'), **({'first_month_price_ngn':config.monthly_intro_price_ngn,'subsequent_month_price_ngn':config.monthly_price_ngn,'intro_eligible':intro_eligible} if p.key=='monthly' else {})} for p in PLANS.values()]

def new_sale_price(config,key,*,intro_eligible=False,require_available=True):
    if key != 'monthly' or (require_available and not availability(config)[key]):
        raise ValueError('Subscription plan unavailable for new purchases')
    value=getattr(config,'monthly_intro_price_ngn' if intro_eligible else 'monthly_price_ngn')
    if type(value) is not int or value<=0:raise ValueError('Invalid subscription price')
    return value
