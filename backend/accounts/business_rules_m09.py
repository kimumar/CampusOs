"""Exact integer-kobo and basis-point policies. No ORM or payment side effects.
Financial values here seed a policy; published revisions are immutable.
"""
from copy import deepcopy
from .pricing_m09_r30 import INTRO_KOBO, MONTHLY_KOBO

ROLES = ('lead','growth','media','partnerships','community')
COMMERCIAL = ('sponsorship','advertising','challenge','campus_business','licensing','employer','renewal')
FEATURE_TIERS = {'account':'free','academics':'academic','pulse':'academic','gigs':'paid','cv':'paid','connect':'free','connect_integration':'academic','circles':'free','opportunities':'paid','worklife':'free'}
_DEFAULT = {
    'intro_price_kobo':INTRO_KOBO, 'monthly_price_kobo':MONTHLY_KOBO, 'intro_enabled':True,
    'new_sales_enabled':True, 'trial_days':3, 'offline_hours':24, 'registration_enabled':True, 'maintenance_mode':False,
    'feature_tiers':dict(FEATURE_TIERS), 'ordinary_commissions':[5000,20000,20000,20000],
    'ambassador_commissions':[5000,20000,20000,20000]+[10000]*8,
    'retention_rewards':[[6,15000],[12,30000]],
    'achievement_tiers':[[n,n*10000] for n in (25,50,100,250,500,1000,2500,5000,10000,25000,50000)],
    'achievement_paid_periods':1, 'achievement_window_months':12,
    'campus_share_bps':750, 'role_share_bps':dict(zip(ROLES,(3000,1750,1750,1750,1750))),
    'commercial_bps':dict(zip(COMMERCIAL,(1500,1500,1500,1000,1000,1000,500))),
    'annual_profit_share_bps':750, 'profit_individual_bps':6000, 'founding_years':5,
    'minimum_payout_kobo':100000, 'incentive_target_bps':3500,
    'free_session_limit':1, 'free_session_window_days':7, 'apply_session_quota':False,
    'founding_positions':25, 'reserve_positions':10, 'founding_university_ids':[],
}

# Policy components whose financial activation must advance as a unit.
PROGRAMME_KEYS = {
    'achievement': ('achievement_tiers','achievement_paid_periods','achievement_window_months','founding_years'),
    'campus': ('campus_share_bps','role_share_bps'),
    'profit': ('annual_profit_share_bps','profit_individual_bps','founding_years'),
    'personal_ledger': ('ordinary_commissions','ambassador_commissions','retention_rewards'),
    'unified_withdrawals': ('minimum_payout_kobo',),
}


def defaults(): return deepcopy(_DEFAULT)


def programme_values(config, name):
    if name not in PROGRAMME_KEYS:raise ValueError('Unknown programme')
    p=validate(config)
    return {key:p[key] for key in PROGRAMME_KEYS[name]}


def integer(x,low=0,high=10**12):
    if type(x) is not int or not low<=x<=high: raise ValueError('Integer outside permitted range')
    return x

def validate(p):
    # Older immutable revisions remain readable: newly introduced controls inherit
    # the reviewed defaults without rewriting historical rows or their fingerprints.
    if type(p) is not dict: raise ValueError('Policy object required')
    p=deepcopy(p)
    for key,value in _DEFAULT.items():
        if key not in p: p[key]=deepcopy(value)
    if set(p)!=set(_DEFAULT): raise ValueError('Unknown policy keys')
    for k in ('intro_enabled','new_sales_enabled','apply_session_quota','registration_enabled','maintenance_mode'):
        if type(p[k]) is not bool: raise ValueError('Boolean required: '+k)
    if type(p['feature_tiers']) is not dict or set(p['feature_tiers'])!=set(FEATURE_TIERS): raise ValueError('Complete feature entitlement matrix required')
    if p['feature_tiers'].get('account')!='free' or any(v not in ('free','academic','paid') for v in p['feature_tiers'].values()): raise ValueError('Invalid feature tier; account access must remain Free')
    for k in ('intro_price_kobo','monthly_price_kobo','minimum_payout_kobo'):integer(p[k],1,10**9)
    integer(p['trial_days'],0,30);integer(p['offline_hours'],1,48)
    if p['monthly_price_kobo']<10000 or p['intro_price_kobo']<10000:raise ValueError('Subscription prices must be at least ₦100 for supported Paystack plan and checkout processing')
    if p['intro_price_kobo']>p['monthly_price_kobo']:raise ValueError('Introductory price exceeds monthly price')
    if p['intro_price_kobo']%100 or p['monthly_price_kobo']%100:raise ValueError('Subscription prices must be whole-naira amounts because current checkout records are stored in NGN')
    for k in ('ordinary_commissions','ambassador_commissions'):
        if type(p[k]) is not list or len(p[k])>120:raise ValueError('Invalid commission schedule')
        for v in p[k]:integer(v,0,10**9)
    for key in ('retention_rewards','achievement_tiers'):
        rows=p[key]
        if type(rows) is not list or len(rows)>200:raise ValueError('Invalid tiers')
        last_n=last_value=0
        for row in rows:
            if type(row) is not list or len(row)!=2:raise ValueError('Invalid tier row')
            n,v=row;integer(n,1,10**7 if key=='achievement_tiers' else 120);integer(v,0,10**12)
            if n<=last_n or (key=='achievement_tiers' and v<last_value):raise ValueError('Nonmonotonic tier')
            last_n,last_value=n,v
    for key,keys in (('role_share_bps',ROLES),('commercial_bps',COMMERCIAL)):
        if type(p[key]) is not dict or set(p[key])!=set(keys):raise ValueError('Invalid allocation categories')
        for v in p[key].values():integer(v,0,10000)
    if sum(p['role_share_bps'].values())!=10000:raise ValueError('Team distribution must equal 100%')
    for k in ('campus_share_bps','annual_profit_share_bps','profit_individual_bps','incentive_target_bps'):integer(p[k],0,10000)
    for k,lo,hi in [('achievement_paid_periods',1,120),('achievement_window_months',1,120),('founding_years',1,30),('free_session_limit',0,1000),('free_session_window_days',1,365),('founding_positions',1,10000),('reserve_positions',0,10000)]:integer(p[k],lo,hi)
    ids=p['founding_university_ids']
    if type(ids) is not list or len(ids)>1000:raise ValueError('Invalid founding university list')
    for value in ids:integer(value,1,2**63-1)
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate university IDs')
    return deepcopy(p)

def percent(amount,bps):return integer(amount)*integer(bps,0,10000)//10000


def subscription_sync_action(config, local_intro_kobo, local_monthly_kobo, provider_states):
    """Fail-closed action for the subscription projection of an immutable policy."""
    p=validate(config)
    if not p['new_sales_enabled']:
        return 'disable'
    same=(local_intro_kobo==p['intro_price_kobo'] and local_monthly_kobo==p['monthly_price_kobo'])
    states=dict(provider_states or {})
    confirmed=set(states)=={'google','paystack'} and all(v in ('confirmed','migration_requested') for v in states.values())
    if states and not confirmed:
        return 'review'
    if same:
        return 'ready'
    if confirmed:
        return 'apply_confirmed'
    return 'review'

def commission(policy,ordinal,ambassador=False):
    integer(ordinal,1,10**6)
    schedule=policy['ambassador_commissions' if ambassador else 'ordinary_commissions']
    return (schedule[ordinal-1] if ordinal<=len(schedule) else 0)+(sum(v for n,v in policy['retention_rewards'] if n==ordinal) if ambassador else 0)

def achievement(policy,count,already=0):
    integer(count,0,10**7);integer(already)
    target=max((v for n,v in policy['achievement_tiers'] if n<=count),default=0)
    return {'entitlement_kobo':target,'increment_kobo':max(0,target-already),'reversal_review_kobo':max(0,already-target)}

def campus(policy,net,eligible_roles=ROLES):
    pool=percent(net,policy['campus_share_bps'])
    # Deterministic rounding; vacancies and rounding residues remain with company.
    parts={r:percent(pool,policy['role_share_bps'][r]) for r in ROLES if r in eligible_roles}
    return {'pool_kobo':pool,'allocations_kobo':parts,'unallocated_kobo':pool-sum(parts.values())}

def commercial(policy,category,net):
    if category not in COMMERCIAL:raise ValueError('Unknown commercial category')
    return percent(net,policy['commercial_bps'][category])

def profit(policy,eligible_profit):
    integer(eligible_profit,-10**12,10**12)
    pool=percent(max(0,eligible_profit),policy['annual_profit_share_bps']);individual=percent(pool,policy['profit_individual_bps'])
    return {'pool_kobo':pool,'individual_kobo':individual,'team_kobo':pool-individual}

def forecast(policy,subscribers,months,net_bps,annual_cost,tax_bps):
    p=validate(policy);integer(subscribers,0,10**6);integer(months,1,120);integer(net_bps,0,10000);integer(annual_cost);integer(tax_bps,0,10000)
    first=p['intro_price_kobo'] if p['intro_enabled'] else p['monthly_price_kobo']
    gross=subscribers*(first+(months-1)*p['monthly_price_kobo']);integer(gross)
    net=percent(gross,net_bps)
    personal=subscribers*sum(commission(p,n,True) for n in range(1,months+1))
    # Conservative largest cost per qualifying subscriber, not a claim of earned bonuses.
    from fractions import Fraction
    rate=max((Fraction(v,n) for n,v in p['achievement_tiers']),default=Fraction(0))
    reserve=(subscribers*rate.numerator+rate.denominator-1)//rate.denominator if months>=p['achievement_paid_periods'] else 0
    team=percent(net,p['campus_share_bps']);before_tax=net-personal-reserve-team-annual_cost
    tax=percent(max(0,before_tax),tax_bps);pool=profit(p,before_tax-tax)['pool_kobo']
    return {'gross_kobo':gross,'net_kobo':net,'personal_kobo':personal,'achievement_reserve_kobo':reserve,'campus_kobo':team,'expenses_kobo':annual_cost,'tax_reserve_kobo':tax,'annual_pool_kobo':pool,'surplus_kobo':before_tax-tax-pool,'reward_bps':(10000*(personal+reserve+team)//net if net else None),'incentive_target_bps':p['incentive_target_bps'],'target_exceeded':bool(net and 10000*(personal+reserve+team)>net*p['incentive_target_bps'])}
