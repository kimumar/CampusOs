"""Portable, non-authorizing R12 controls. All money is integer kobo."""
from datetime import timedelta
from urllib.parse import urlsplit


def release_config(data,categories):
    if not isinstance(data,dict) or set(data)!={'minimum_build','recommended_build','update_url','disabled_notifications','retention_push_enabled','community_writes_enabled'}:
        raise ValueError('Exact release control fields required')
    lo,hi=data['minimum_build'],data['recommended_build']
    if type(lo) is not int or type(hi) is not int or not 0<=lo<=hi<=2100000000:raise ValueError('Invalid build range')
    url=data['update_url']
    if not isinstance(url,str) or len(url)>500:raise ValueError('Invalid update URL')
    if url:
        u=urlsplit(url)
        if u.scheme!='https' or u.netloc!='play.google.com' or u.path!='/store/apps/details' or u.fragment or u.query!='id=com.example.campusos_mobile':raise ValueError('Use an HTTPS Google Play listing')
    if hi and not url:raise ValueError('Update listing required')
    off=data['disabled_notifications']
    if not isinstance(off,list) or any(type(x) is not str or x not in categories for x in off) or len(set(off))!=len(off):raise ValueError('Unknown notification category')
    if any(type(data[k]) is not bool for k in ('retention_push_enabled','community_writes_enabled')):raise ValueError('Boolean switches required')
    return {**data,'disabled_notifications':sorted(off)}


def update_state(config,build):
    if not isinstance(build,str) or not build.isascii() or not build.isdecimal() or len(build)>10:build=0
    else:build=int(build)
    if not 0<=build<=2100000000:build=0
    if build<config['minimum_build']:return 'required'
    if build<config['recommended_build']:return 'recommended'
    return 'current'


def week_bounds(day):
    if day.weekday()!=0:raise ValueError('Week must begin Monday')
    return day,day+timedelta(days=7)


def score(metrics):
    # Reporting-only provisional weights, never used for cash or eligibility.
    keys=('verified_new_paid','reviewed_leads','funded_contracts')
    if set(metrics)!=set(keys) or any(type(metrics[k]) is not int or metrics[k]<0 for k in keys):raise ValueError('Invalid metrics')
    return 5*metrics[keys[0]]+2*metrics[keys[1]]+3*metrics[keys[2]]


def invoice_state(*,voided,funded,returned,total,due,now):
    if any(type(x) is not int for x in (funded,returned,total)) or not 0<=returned<=funded<=total or total<=0:raise ValueError('Invoice reconciliation conflict')
    if voided:
        if funded:raise ValueError('Funded invoice cannot be voided')
        return 'void'
    if funded and returned==funded:return 'refunded'
    if returned:return 'partially_refunded'
    if funded==total:return 'paid'
    if funded:return 'partially_paid_overdue' if now>=due else 'partially_paid'
    return 'overdue' if now>=due else 'issued'


def recovery_lines(kind,amount,already,original):
    if kind not in ('tax','direct_cost') or any(type(x) is not int for x in (amount,already,original)) or not 0<amount<=original-already or already<0:raise ValueError('Recovery exceeds original reviewed cost')
    account={'tax':'tax_expense','direct_cost':'commercial_direct_cost_expense'}[kind]
    return [('bank',amount,0),(account,0,amount)]
