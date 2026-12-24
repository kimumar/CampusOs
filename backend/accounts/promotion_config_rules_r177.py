"""Static house creative only; never generated, billed, or given external actions."""
from cwic.internal_promotions_m25b import PROMOTIONS
from .campaign_rules_r64 import text
PLACEMENTS=tuple(x['placement'] for x in PROMOTIONS)
DEFAULT={x['placement']:{'headline':x['headline'],'body':x['body'],'enabled':True} for x in PROMOTIONS}
def validate(raw):
    if type(raw) is not dict or set(raw)!=set(PLACEMENTS):raise ValueError('Complete promotion policy required')
    result={}
    for k,v in raw.items():
        if type(v) is not dict or set(v)!= {'headline','body','enabled'} or type(v['enabled']) is not bool:raise ValueError('Invalid static promotion')
        result[k]={'headline':text(v['headline'],120),'body':text(v['body'],600),'enabled':v['enabled']}
    return result
