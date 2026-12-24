"""Owner-friendly exact unit conversion. Never coerce a float into financial values."""
from decimal import Decimal, InvalidOperation
from .business_rules_m09 import validate, ROLES, COMMERCIAL
import re

MONEY=('intro_price_kobo','monthly_price_kobo','minimum_payout_kobo')
PERCENT=('campus_share_bps','annual_profit_share_bps','profit_individual_bps','incentive_target_bps')
INTS=('trial_days','offline_hours','achievement_paid_periods','achievement_window_months','founding_years','free_session_limit','free_session_window_days','founding_positions','reserve_positions')
BOOLS=('intro_enabled','new_sales_enabled','apply_session_quota','registration_enabled','maintenance_mode')


def exact_hundred(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,14}(\.[0-9]{1,2})?',value.strip()):raise ValueError('Enter a nonnegative number with at most two decimals')
    try:return int(Decimal(value.strip())*100)
    except InvalidOperation:raise ValueError('Invalid number')


def whole(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,19}',value.strip()):raise ValueError('Enter a whole number')
    return int(value)


def display(value):return f'{value//100}.{value%100:02d}'


def editor(config):
    p=validate(config);fields=[]
    def field(key,label,value,kind='text',hint=''):
        fields.append(dict(key=key,label=label,value=value,kind=kind,hint=hint))
    for k,label in zip(MONEY,('First eligible month (₦)','Monthly renewal (₦)','Minimum withdrawal (₦)')):field(k,label,display(p[k]))
    for k,label in zip(PERCENT,('Monthly campus share (%)','Annual profit share (%)','Individual share of profit pool (%)','Lifecycle incentive target (%)')):field(k,label,display(p[k]))
    for k in INTS:field(k,k.replace('_',' ').capitalize(),str(p[k]))
    for k in BOOLS:field(k,k.replace('_',' ').capitalize(),p[k],kind='checkbox')
    for k in ('ordinary_commissions','ambassador_commissions'):field(k,k.replace('_',' ').capitalize()+' (₦ per paid month)',', '.join(display(v) for v in p[k]),hint='Comma-separated amounts, one per paid month; empty means no commissions.')
    for k,label in (('retention_rewards','Retention bonuses'),('achievement_tiers','Achievement total entitlements')):field(k,label+' (threshold: ₦)', '\n'.join(f'{n}: {display(v)}' for n,v in p[k]),kind='textarea',hint='One threshold: amount pair per line, increasing thresholds.')
    for k,keys in (('role_share_bps',ROLES),('commercial_bps',COMMERCIAL)):
        for r in keys:field(k+'__'+r,f'{k.replace("_bps", "").replace("_", " ").capitalize()} — {r} (%)',display(p[k][r]))
    field('feature_tiers','Feature access tiers (feature: free|academic|paid)', '\n'.join(f'{k}: {v}' for k,v in p['feature_tiers'].items()),kind='textarea',hint='One feature: tier per line. Account must remain Free.')
    field('founding_university_ids','Founding university registry IDs',', '.join(map(str,p['founding_university_ids'])),hint='Comma-separated registry IDs.')
    return fields


def parse_editor(data):
    # Build full configuration from explicit fields; absent numeric fields fail closed.
    p={}
    for k in MONEY+PERCENT:p[k]=exact_hundred(data[k])
    for k in INTS:p[k]=whole(data[k])
    for k in BOOLS:
        v=data.get(k)
        if v not in (None,'yes'):raise ValueError('Invalid checkbox value')
        p[k]=v=='yes'
    for k in ('ordinary_commissions','ambassador_commissions'):
        raw=data[k].strip();p[k]=[exact_hundred(x) for x in raw.split(',')] if raw else []
    for k in ('retention_rewards','achievement_tiers'):
        raw=data[k].strip();p[k]=[]
        for line in raw.splitlines():
            if not line.strip():continue
            n,v=line.split(':');p[k].append([whole(n),exact_hundred(v)])
    for k,keys in (('role_share_bps',ROLES),('commercial_bps',COMMERCIAL)):
        p[k]={r:exact_hundred(data[k+'__'+r]) for r in keys}
    raw=data['feature_tiers'].strip();p['feature_tiers']={}
    for line in raw.splitlines():
        if not line.strip():continue
        key,value=line.split(':',1);key=key.strip();value=value.strip()
        if key in p['feature_tiers']:raise ValueError('Duplicate feature tier')
        p['feature_tiers'][key]=value
    raw=data['founding_university_ids'].strip();p['founding_university_ids']=[whole(v) for v in raw.split(',')] if raw else []
    return validate(p)


# The nonstandard-price settlement path is not yet universally supported.
# Keep prices visible but not editable from any owner configuration POST.
LOCKED_PRICING = ('intro_price_kobo','monthly_price_kobo','intro_enabled')


def owner_editor(config):
    return [f for f in editor(config) if f['key'] not in LOCKED_PRICING]


def owner_config(data, baseline, *, typed):
    base=validate(baseline)
    if typed:
        values=dict(data.items())
        for key in LOCKED_PRICING:
            if key in values:raise ValueError('Subscription pricing is read-only pending complete settlement support')
        for key in LOCKED_PRICING[:2]:values[key]=display(base[key])
        if base['intro_enabled']:values['intro_enabled']='yes'
        config=parse_editor(values)
    else:
        import json
        raw=json.loads(data['configuration'])
        if type(raw) is not dict or set(raw)-set(base) or not (set(base)-set(LOCKED_PRICING))<=set(raw):raise ValueError('Complete policy object required')
        for key in LOCKED_PRICING:
            if key in raw and (type(raw[key]) is not type(base[key]) or raw[key]!=base[key]):raise ValueError('Subscription pricing is read-only pending complete settlement support')
            raw[key]=base[key]
        config=validate(raw)
    return config
