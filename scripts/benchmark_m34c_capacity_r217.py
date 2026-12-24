"""Offline synthetic capacity scenarios for the approved R216-POL1 target.
Historical R216 policy target (superseded); not current quota guidance.
Use benchmark_capacity_r343.py for current/inactive OWNER1 scenarios.
No model, database, network, actual benchmark or activation. The real shared
reservation and queue arithmetic is reused; physical host acceptance is separate.
"""
import argparse,json,hashlib,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from cwic.capacity_rules_m27b import reserve_lanes,queue_slot,DEFAULT
from cwic.career_ai_rules_r139 import RESERVE_SECONDS


def scenario(paid,sponsored,lifetime,free,*,paid_daily,free_daily,safe_seconds,peak):
    values=(paid,sponsored,lifetime,free,paid_daily,free_daily,safe_seconds,peak)
    if any(type(x) is not int or x<0 for x in values) or max(paid,sponsored,lifetime,free)>100000 or not 1<=safe_seconds<=86400 or not 0<=paid_daily<=25 or not 0<=free_daily<=1 or peak>100000:raise ValueError('Invalid synthetic capacity scenario')
    policy=json.loads((ROOT/'BUILD_POLICY.json').read_text())['approved_allowance_storage_scope']
    raw=(ROOT/policy['path']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=policy['sha256']:raise ValueError('Approved target policy pin differs')
    limits=json.loads(raw)['allowances']['approved_target'];equivalent=paid+sponsored+lifetime
    requested=equivalent*paid_daily;free_requested=free*free_daily
    used={'paid_academic':0,'free_promo':0,'career_discovery':0};master=0
    def admit(lane,demand):
        nonlocal master
        count=0
        # No inference and no unbounded loop: one safe reservation at a time.
        for _ in range(min(demand,safe_seconds//RESERVE_SECONDS+1)):
            result=reserve_lanes(safe_seconds,used,master,lane,RESERVE_SECONDS)
            if result is None:break
            _,master,used[lane]=result;count+=1
        return count
    paid_admitted=admit('paid_academic',requested)
    free_admitted=admit('free_promo',free_requested)
    leases=[0]*8;queued=0
    # One active sequence plus existing bounded application waiting slots.
    for _ in range(max(0,min(peak-1,8))):
        i=queue_slot(leases,100,DEFAULT['queue_limit'])
        if i is None:break
        leases[i]=103;queued+=1
    active=1 if peak else 0
    return {'profile':'historical_R216_superseded_target_current_reservation_arithmetic','synthetic_only':True,'activation':False,'actual_host_measured':False,'model_workflow_reserved_seconds':RESERVE_SECONDS,'safe_daily_seconds_assumption':safe_seconds,'plus_equivalent_accounts':equivalent,'paid_daily_requested':requested,'paid_daily_admitted_upper_bound':paid_admitted,'paid_daily_unserved':requested-paid_admitted,'free_daily_requested':free_requested,'free_residual_admitted_upper_bound':free_admitted,'free_residual_unserved':free_requested-free_admitted,'free_reserved_seconds':used['free_promo'],'all_reserved_seconds':master,'plus_target_monthly_requested':equivalent*limits['plus_generation_monthly'],'plus_target_logical_daily_requests':equivalent*limits['plus_logical_daily'],'monthly_model_reservation_upper_bound_30_days':(safe_seconds//RESERVE_SECONDS)*30,'peak_arrivals':peak,'peak_active':active,'peak_waiting_upper_bound':queued,'peak_rejected_lower_bound':max(0,peak-active-queued),'limitations':'Paid-first synthetic ordering; no career/optional demand, downtime, actual latency, power cost or native queue scheduling measured. Free monthly cap and account quotas remain enforced in actual application; no activation.'}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key,default in [('paid',150),('sponsored',25),('lifetime',25),('free',800),('paid-daily',25),('free-daily',1),('safe-seconds',86400),('peak',20)]:parser.add_argument('--'+key,type=int,default=default)
    args=parser.parse_args();print(json.dumps(scenario(args.paid,args.sponsored,args.lifetime,args.free,paid_daily=args.paid_daily,free_daily=args.free_daily,safe_seconds=args.safe_seconds,peak=args.peak),indent=2))
