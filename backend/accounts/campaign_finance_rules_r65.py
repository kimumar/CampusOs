"""Integer-kobo direct campaign subledger projection; the shared journal is authoritative."""
from .business_rules_m09 import integer


def remaining_fee(total, prize, state):
    """One recognition of the exact delivered fee remaining after unearned returns."""
    integer(total,1);integer(prize,0,total-1)
    if state['collected']!=total or state['recognized'] or state['earned_refund']:
        raise ValueError('Full original funding and unrecognized fee required')
    remaining=total-prize-integer(state['fee_refund'],0,total-prize)
    if remaining<=0:raise ValueError('No remaining fee to recognize')
    return remaining


def project(total, prize, events):
    integer(total,1);integer(prize,0,total-1)
    state=dict(collected=0, recognized=0, fee_refund=0, prize_refund=0, prize_paid=0, earned_refund=0,provider_fees=0,tax_assessed=0,tax_paid=0,tax_recovered=0,direct_cost=0,cost_recovered=0,chargeback_recovered=0)
    fee=total-prize;receipt_mode=None;reversals={}
    for index,(op,n,bucket) in enumerate(events):
        integer(n,1)
        s=state
        if op in ('receive','provider_receive','provider_allocate'):
            if receipt_mode is not None and receipt_mode!=op:raise ValueError('Mixed commercial funding routes')
            receipt_mode=op
            if s['collected']+n>total or s['fee_refund'] or s['prize_refund']:raise ValueError('Collection exceeds invoice or follows cancellation')
            s['collected']+=n
            if op in ('provider_receive','provider_allocate'):
                provider_fee=integer(bucket,0,n-1)
                if op=='provider_receive' and (s['collected']!=total or n!=total or s['provider_fees']):raise ValueError('Whole commercial checkout settlement required')
                s['provider_fees']+=provider_fee
                lines=[('bank' if op=='provider_receive' else 'provider_clearing',n-provider_fee,0),('deferred_revenue',0,n)]+([('processing_expense',provider_fee,0)] if provider_fee else [])
            else:
                if bucket:raise ValueError('Unexpected receipt allocation')
                lines=[('bank',n,0),('deferred_revenue',0,n)]
        elif op=='recognize':
            if bucket or n!=remaining_fee(total,prize,s):raise ValueError('Exact remaining funded fee required')
            s['recognized']+=n
            lines=[('deferred_revenue',n,0),('commercial_revenue',0,n)]
        elif op=='recognize_period':
            if bucket or prize or s['collected']!=total or n>fee-s['fee_refund']+s['earned_refund']-s['recognized']:
                raise ValueError('Period recognition exceeds remaining funded fee')
            s['recognized']+=n
            lines=[('deferred_revenue',n,0),('commercial_revenue',0,n)]
        elif op=='prize':
            if s['collected']!=total or s['prize_paid']+s['prize_refund']+n>prize:raise ValueError('Prize exceeds independently reserved funding')
            s['prize_paid']+=n
            lines=[('deferred_revenue',n,0),('bank',0,n)]
        elif op=='refund':
            # Collections allocate fee first, then restricted prize funds.
            if bucket=='fee':
                if s['fee_refund']+n>min(fee,s['collected']):raise ValueError('Refund exceeds received fee')
                earned=min(n,s['recognized']-s['earned_refund']); deferred=n-earned
                s['fee_refund']+=n;s['earned_refund']+=earned
                lines=[]
                if earned:lines.append(('commercial_revenue',earned,0))
                if deferred:lines.append(('deferred_revenue',deferred,0))
                lines.append(('bank',0,n))
            elif bucket=='prize':
                if s['prize_refund']+s['prize_paid']+n>max(0,s['collected']-fee):raise ValueError('Refund exceeds unused collected prize funds')
                s['prize_refund']+=n
                lines=[('deferred_revenue',n,0),('bank',0,n)]
            else:raise ValueError('Explicit refund allocation required')
        elif op in ('provider_refund','provider_refund_allocate'):
            # A single independently verified provider reversal may cover both buckets.
            fee_part=integer(bucket,0,n);prize_part=n-fee_part
            if s['fee_refund']+fee_part>min(fee,s['collected']) or s['prize_refund']+s['prize_paid']+prize_part>max(0,s['collected']-fee):raise ValueError('Provider reversal exceeds unreturned funding')
            earned=min(fee_part,s['recognized']-s['earned_refund']);deferred=fee_part-earned+prize_part
            s['fee_refund']+=fee_part;s['prize_refund']+=prize_part;s['earned_refund']+=earned
            lines=([('commercial_revenue',earned,0)] if earned else [])+([('deferred_revenue',deferred,0)] if deferred else [])+[(('provider_clearing' if op=='provider_refund_allocate' else 'bank'),0,n)]
            reversals[index]=[fee_part,earned,prize_part]
        elif op=='chargeback_restore':
            # Explicit portions of the original reversal, never new revenue or a new receipt.
            if not isinstance(bucket,dict) or set(bucket)!={'original','fee','earned'}:raise ValueError('Exact original reversal allocation required')
            original=integer(bucket['original'],0,index-1)
            if original not in reversals:raise ValueError('Original provider reversal required')
            fee_part=integer(bucket['fee'],0,n);earned=integer(bucket['earned'],0,fee_part);prize_part=n-fee_part
            available_fee,available_earned,available_prize=reversals[original]
            if earned>available_earned or fee_part-earned>available_fee-available_earned or prize_part>available_prize:raise ValueError('Restoration exceeds original unrecovered allocation')
            reversals[original]=[available_fee-fee_part,available_earned-earned,available_prize-prize_part]
            s['fee_refund']-=fee_part;s['earned_refund']-=earned;s['prize_refund']-=prize_part;s['chargeback_recovered']+=n
            deferred=n-earned
            lines=[('bank',n,0)]+([('commercial_revenue',0,earned)] if earned else [])+([('deferred_revenue',0,deferred)] if deferred else [])
        elif op=='tax_assess':
            if bucket:raise ValueError('Unexpected tax allocation')
            s['tax_assessed']+=n;lines=[('tax_expense',n,0),('tax_payable',0,n)]
        elif op=='tax_pay':
            if bucket or s['tax_paid']+n>s['tax_assessed']:raise ValueError('Tax exceeds campaign assessment')
            s['tax_paid']+=n;lines=[('tax_payable',n,0),('bank',0,n)]
        elif op=='direct_cost':
            if bucket:raise ValueError('Unexpected cost allocation')
            s['direct_cost']+=n;lines=[('commercial_direct_cost_expense',n,0),('bank',0,n)]
        elif op in ('tax_recover','cost_recover'):
            if bucket or not s['fee_refund']:raise ValueError('Earlier reviewed fee refund required')
            key,cap,account=('tax_recovered','tax_paid','tax_expense') if op=='tax_recover' else ('cost_recovered','direct_cost','commercial_direct_cost_expense')
            if s[key]+n>s[cap]:raise ValueError('Recovery exceeds original reviewed payment')
            s[key]+=n;lines=[('bank',n,0),(account,0,n)]
        else:raise ValueError('Unknown accounting operation')
        yield dict(s),lines


def balances(total,prize,events):
    state=dict(collected=0,recognized=0,fee_refund=0,prize_refund=0,prize_paid=0,earned_refund=0,provider_fees=0,tax_assessed=0,tax_paid=0,tax_recovered=0,direct_cost=0,cost_recovered=0,chargeback_recovered=0)
    for state,_ in project(total,prize,events):pass
    state['returned']=state['fee_refund']+state['prize_refund']
    state['gross_returned']=state['returned']+state['chargeback_recovered']
    state['deferred']=state['collected']-state['recognized']-state['returned']+state['earned_refund']-state['prize_paid']
    state['net_revenue']=state['recognized']-state['earned_refund']
    state['net_contribution']=state['net_revenue']-state['provider_fees']-state['tax_assessed']+state['tax_recovered']-state['direct_cost']+state['cost_recovered']
    if state['deferred']<0:raise ValueError('Negative contract deferred balance')
    return state
