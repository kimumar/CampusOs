"""Exact integer-kobo reporting and referral anomaly review; no financial decisions."""
import hashlib
import json

CATEGORIES=('personal_commission','achievement_bonus','campus_revenue','commercial_commission','annual_profit_share')

def money(v):
    if type(v) is not int or v<0: raise ValueError('Nonnegative integer kobo required')
    return v

def sustainability(settlements, rewards, *, unknown=0, consistent=False):
    """Current retained proceeds of the selected bank-date cohort, and separate
    journal-date reward expense movement. Never infer distributable profit."""
    unknown=money(unknown)
    gross=net=refunds=0; seen=set()
    for r in settlements:
        key=(r['provider'],r['source_id'])
        if key[0] not in ('paystack','google','opay') or type(key[1]) is not int or key[1]<1 or key in seen:raise ValueError('Duplicate/unknown settlement')
        seen.add(key)
        g,n,f=map(money,(r['gross_kobo'],r['net_kobo'],r['refund_kobo']))
        if not 0<n<=g or f>g:raise ValueError('Inconsistent settlement amounts')
        gross+=g;net+=n;refunds+=f
    if set(rewards) not in (set(CATEGORIES),set(CATEGORIES)|{'university_month_profit'}):raise ValueError('Reward categories incomplete')
    rows=[]
    for c in (*CATEGORIES,*(['university_month_profit'] if 'university_month_profit' in rewards else [])):
        a,b=map(money,rewards[c]);rows.append({'category':c,'accrued_kobo':a,'reversed_kobo':b,'net_kobo':a-b})
    cost=sum(x['net_kobo'] for x in rows)
    retained=net-refunds
    # Refund gross is not net bank debit. A conservative proxy, not cash/net profit.
    available=consistent is True and unknown==0 and bool(seen)
    return {'reviewed_settlements':len(seen),'unresolved_settlements':unknown,'gross_kobo':gross,'bank_net_kobo':net,'verified_refund_gross_kobo':refunds,'retained_proxy_kobo':retained,'reward_rows':rows,'net_reward_movement_kobo':cost,'contribution_proxy_kobo':retained-cost if available else None,'alert':('reward_movement_exceeds_retained_proxy' if available and cost>retained else 'review_incomplete' if not available else 'no_proxy_alert'),'consistent_snapshot':consistent is True}

def referral_findings(rows):
    """Local recorded anomalies only; absence of a flag is not proof of legitimacy."""
    seen=set();by_period={};out={}
    for r in rows:
        ident=r['commission_id']
        if type(ident) is not int or ident<1 or ident in seen:raise ValueError('Invalid/duplicate commission record')
        seen.add(ident);flags=[]
        if r['buyer']==r['referrer']:flags.append('self_referral')
        if r['sandbox'] is not False:flags.append('sandbox_receipt')
        if r['attribution_matches'] is not True:flags.append('attribution_conflict')
        if r['partner_conflict'] is True:flags.append('partner_conflict')
        if r['expected_kobo'] is None or r['expected_kobo']!=r['amount_kobo']:flags.append('frozen_policy_review')
        if money(r['amount_kobo'])==0 or r['amount_kobo']>money(r['receipt_kobo']):flags.append('invalid_amount')
        if type(r['period']) is not int or r['period']<1:flags.append('invalid_paid_period')
        else:by_period.setdefault((r['buyer'],r['period']),[]).append(ident)
        out[ident]=(dict(r),flags)
    for ids in by_period.values():
        if len(ids)>1:
            for ident in ids:
                out[ident][1].append('duplicate_paid_ordinal');out[ident][0]['duplicate_peers']=sorted(set(ids)-{ident})
    result=[]
    for ident,(r,flags) in sorted(out.items()):
        if flags:
            flags=sorted(flags)
            # Account identifiers are included only in the hash, never returned.
            witness=hashlib.sha256(json.dumps([r,flags],sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()
            result.append({'commission_id':ident,'flags':flags,'witness':witness})
    return result


def journal_sustainability(accounting, *, consistent, unmatched, unposted, unresolved):
    """Recorded period journal totals; refuse ratio/coverage conclusions if reconciliation is incomplete."""
    if set(accounting)!={'revenue_kobo','expenses_kobo','surplus_kobo'}:raise ValueError('Incomplete journal totals')
    revenue,expenses,surplus=(accounting[k] for k in ('revenue_kobo','expenses_kobo','surplus_kobo'))
    if any(type(x) is not int for x in (revenue,expenses,surplus)) or revenue-expenses!=surplus:raise ValueError('Inconsistent journal totals')
    counts=tuple(money(x) for x in (unmatched,unposted,unresolved))
    incomplete=consistent is not True or any(counts)
    return {'status':'review_incomplete' if incomplete else 'recorded_deficit' if surplus<0 else 'recorded_nonnegative_surplus',
            'journal_expense_percent':round(100*expenses/revenue,2) if not incomplete and revenue>0 and expenses>=0 else None,
            'journal_surplus_kobo':surplus if not incomplete else None,
            'provider_completeness_verified':False}


def attribution_findings(rows):
    """Exact recorded conflicts before a commission exists; no fraud conviction."""
    found=[];seen=set()
    for r in rows:
        kind,ident=r['kind'],r['id']
        if kind not in ('direct','organic') or type(ident) is not int or ident<1 or (kind,ident) in seen:
            raise ValueError('Invalid attribution identity')
        seen.add((kind,ident));flags=[]
        if r['buyer']==r['promoter']:flags.append('self_attribution')
        if kind=='direct':
            if r['partner_conflict'] is True:flags.append('dual_financial_attribution')
            if r['reciprocal'] is True:flags.append('reciprocal_invitation')
        else:
            if r['window_valid'] is False:flags.append('outside_campaign_authorized_window')
        if flags:
            flags.sort()
            witness=hashlib.sha256(json.dumps([r,flags],sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()
            found.append({'kind':kind,'id':ident,'flags':flags,'witness':witness})
    return sorted(found,key=lambda r:(r['kind'],r['id']))
