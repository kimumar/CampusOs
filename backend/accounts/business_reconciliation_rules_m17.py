"""Exact, deterministic shadow allocation; no implied entitlement or provider fees."""
from .business_rules_m09 import integer, validate


def allocate_net(gross_rows,net):
    integer(net,1)
    if type(gross_rows) is not list or not 1<=len(gross_rows)<=500:raise ValueError('Bounded gross rows required')
    seen=set();total=0
    for i,gross in gross_rows:
        integer(i,1,2**63-1);integer(gross,1)
        if i in seen:raise ValueError('Duplicate payment')
        seen.add(i);total+=gross
    if net>total:raise ValueError('Net exceeds gross')
    portions={i:net*g//total for i,g in gross_rows}
    left=net-sum(portions.values())
    for i,g in sorted(gross_rows,key=lambda row:(-(net*row[1]%total),row[0]))[:left]:portions[i]+=1
    return portions


def compare_prices(policy,live_intro,live_monthly,live_sales):
    p=validate(policy);integer(live_intro,1);integer(live_monthly,1)
    if type(live_sales) is not bool:raise ValueError('Invalid live sale state')
    differences=[]
    if p['intro_price_kobo']!=live_intro:differences.append('intro_price_kobo')
    if p['monthly_price_kobo']!=live_monthly:differences.append('monthly_price_kobo')
    if p['new_sales_enabled']!=live_sales:differences.append('new_sales_enabled')
    if not p['intro_enabled']:differences.append('intro_enabled')
    return {'planning_intro_kobo':p['intro_price_kobo'],'planning_monthly_kobo':p['monthly_price_kobo'],'existing_intro_kobo':live_intro,'existing_monthly_kobo':live_monthly,'different_fields':differences,'existing_fixed_google_guard_matches':live_intro==p['intro_price_kobo'] and live_monthly==p['monthly_price_kobo'] and live_sales,'provider_verified':False}
