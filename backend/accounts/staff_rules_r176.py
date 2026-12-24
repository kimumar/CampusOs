"""Dormant delegated capabilities. No grant can authorize a request before STAFF03."""
from .campaign_rules_r64 import text
BUNDLES={
 'career':('gigs','opportunities','employers','discovery'),
 'commercial':('ads','deals','events','partnerships','ambassadors','sponsorship','referrals','promotions'),
 'academic':('registry','representatives','academic_resources','competitions','certificates'),
 'support':('tickets','account_assistance','circles','community_reports','notices'),
 'finance':('subscription_review','reconciliation','withdrawal_review','commission_review','financial_reports'),
 'operations':('worker_monitor','worker_control','diagnostics','incident_reports','worklife_catalogue'),
}
ACTIONS=('view','create','edit','approve','publish','suspend','remove','export')
# Finance is review/prepare only; permission names cannot encode payout, pricing or owner security.
CAPABILITIES=frozenset(f'{m}.{a}' for group,modules in BUNDLES.items() for m in modules for a in (('view','create','edit') if group=='finance' else ('view','create','edit','approve','publish','suspend','remove','export')))
CAPABILITIES |= frozenset({'worker_control.start','worker_control.stop'})

def validate_grant(raw):
    from .executive_action_rules_r176 import timestamp,fields
    fields(raw,('user_id','bundles','capabilities','institution_ids','expires_at','operation'))
    uid=text(raw['user_id'],80);operation=raw['operation']
    if operation not in ('invite','assign','modify','suspend','revoke'):raise ValueError('Invalid staff operation')
    for name,allowed in [('bundles',set(BUNDLES)),('capabilities',CAPABILITIES)]:
        value=raw[name]
        if type(value) is not list or len(value)>len(allowed) or any(type(x) is not str or x not in allowed for x in value) or len(set(value))!=len(value):raise ValueError('Invalid '+name)
    ids=raw['institution_ids']
    if type(ids) is not list or len(ids)>250 or any(type(x) is not int or x<1 for x in ids) or len(ids)!=len(set(ids)):raise ValueError('Invalid institution scope')
    timestamp(raw['expires_at'])
    expanded=set(raw['capabilities'])
    for group in raw['bundles']:
        expanded.update(x for x in CAPABILITIES if x.split('.')[0] in BUNDLES[group] and x.endswith('.view'))
    # Bundles default to read only; more actions must be explicitly selected.
    return {**raw,'user_id':uid,'bundles':sorted(raw['bundles']),'capabilities':sorted(expanded),'institution_ids':sorted(ids)}

def staff_authorized(*args,**kwargs):return False
