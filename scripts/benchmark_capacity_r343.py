"""Synthetic demand and shared-reservation ceiling under approved current policy.
No inference, account data, activation or measured host/financial acceptance.
"""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from cwic.capacity_rules_m27b import DEFAULT,TARGET_DEFAULT,reserve_lanes,queue_slot
from cwic.career_ai_rules_r139 import RESERVE_SECONDS

def scenario(paid,sponsored,lifetime,free,*,paid_daily,free_daily,safe_seconds,peak,profile='active_baseline'):
    args=(paid,sponsored,lifetime,free,paid_daily,free_daily,safe_seconds,peak)
    if any(type(x) is not int or x<0 for x in args) or max(args[:6]+(peak,))>100000 or not 1<=safe_seconds<=86400:raise ValueError('Invalid synthetic input')
    if profile not in ('active_baseline','intended_inactive'):raise ValueError('Invalid profile')
    p=DEFAULT if profile=='active_baseline' else TARGET_DEFAULT
    if DEFAULT['promo_daily'] or DEFAULT['promo_monthly'] or DEFAULT['free_promo']:raise ValueError('Free generation policy mismatch')
    equivalent=paid+sponsored+lifetime
    demand=equivalent*paid_daily;eligible=equivalent*min(paid_daily,p['plus_daily']);free_demand=free*free_daily
    used={'paid_academic':0,'free_promo':0,'career_discovery':0};master=0;admitted=0
    for _ in range(min(eligible,safe_seconds//RESERVE_SECONDS)):
        result=reserve_lanes(safe_seconds,used,master,'paid_academic',RESERVE_SECONDS)
        if result is None:break
        _,master,used['paid_academic']=result;admitted+=1
    if reserve_lanes(safe_seconds,used,master,'free_promo',RESERVE_SECONDS) is not None:raise ValueError('Free residual reservation enabled')
    leases=[0]*8;waiting=0
    for _ in range(min(max(0,peak-1),8)):
        i=queue_slot(leases,100,DEFAULT['queue_limit'])
        if i is None:break
        leases[i]=103;waiting+=1
    active=int(bool(peak));monthly=min(equivalent*p['plus_monthly'],admitted*30)
    return dict(profile=profile,policy_reference='R286-OWNER1',synthetic_only=True,activation=False,actual_host_measured=False,plus_equivalent_accounts=equivalent,plus_logical_daily_ceiling=equivalent*p['core_plus'],free_logical_daily_ceiling=free*DEFAULT['core_free'],paid_daily_requested=demand,paid_daily_quota_eligible_upper_bound=eligible,paid_daily_reserved_upper_bound=admitted,paid_daily_unserved=demand-admitted,paid_monthly_30_day_upper_bound=monthly,free_daily_requested=free_demand,free_daily_reserved=0,free_daily_unserved=free_demand,reserved_seconds=master,safe_daily_seconds_assumption=safe_seconds,peak_arrivals=peak,peak_active_upper_bound=active,peak_waiting_upper_bound=waiting,peak_rejected_lower_bound=max(0,peak-active-waiting),limitations='Synthetic baseline or inactive target only; assumes same daily demand for 30 days, no career load, no measured host, actual quota history, availability, cost or latency. Not activation or capacity certification.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key,default in [('paid',150),('sponsored',25),('lifetime',25),('free',800),('paid-daily',10),('free-daily',0),('safe-seconds',86400),('peak',20)]:parser.add_argument('--'+key,type=int,default=default)
    parser.add_argument('--profile',choices=('active_baseline','intended_inactive'),default='active_baseline');a=parser.parse_args()
    print(json.dumps(scenario(a.paid,a.sponsored,a.lifetime,a.free,paid_daily=a.paid_daily,free_daily=a.free_daily,safe_seconds=a.safe_seconds,peak=a.peak,profile=a.profile),indent=2))
