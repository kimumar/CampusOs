"""OWNER1 monthly university allocation review: exact kobo, no financial writes.

This reconciles a documented *candidate accounting allocation*, not an approved
cash-basis entitlement. All included P&L lines must be covered exactly once.
No default allocation weights or reserve are invented. Until the methodology
and settlement attribution have independently been accepted, no payout follows.
"""
from datetime import datetime
from zoneinfo import ZoneInfo
from cwic.finance_rules053 import REVENUE, EXPENSES
from .financial_core_rules_m14 import profit_pool
from .business_rules_m09 import integer

MAX_LINES = 5000
MAX_PARTS = 20000
MAX_KOBO = 10**15


def monthly_period(start, end, now):
    tz = ZoneInfo('Africa/Lagos')
    if any(not isinstance(x, datetime) or x.utcoffset() is None for x in (start,end,now)):
        raise ValueError('Aware financial month required')
    start,end = start.astimezone(tz),end.astimezone(tz)
    if any(x.day != 1 or any((x.hour,x.minute,x.second,x.microsecond)) for x in (start,end)):
        raise ValueError('Exact Lagos calendar month required')
    if (end.year*12+end.month)-(start.year*12+start.month) != 1 or end > now:
        raise ValueError('One completed calendar month required')
    return start,end


def allocate_review(lines, allocations, university_ids):
    """Rows (line_id, account, debit, credit); allocations use positive absolute
    kobo, signed according to the actual journal line. None means unassigned.
    No reserve deduction, since OWNER1 did not approve a new reserve.
    """
    ids=set(university_ids)
    if any(type(x) is not int or x<=0 for x in ids):raise ValueError('Invalid university registry')
    if not isinstance(lines,(list,tuple)) or len(lines)>MAX_LINES:raise ValueError('Bounded journal inventory required')
    if not isinstance(allocations,list) or len(allocations)!=len(lines):raise ValueError('Every journal line must be allocated exactly once')
    source={}; totals={}; parts_count=0
    for row in lines:
        if not isinstance(row,(list,tuple)) or len(row)!=4:raise ValueError('Invalid journal line')
        line,account,debit,credit=row
        integer(line,1,2**63-1);integer(debit,0,MAX_KOBO);integer(credit,0,MAX_KOBO)
        if line in source or account not in REVENUE|EXPENSES or bool(debit)==bool(credit):raise ValueError('Invalid or repeated P&L line')
        source[line]=(account,credit-debit if account in REVENUE else debit-credit)
    seen=set()
    for row in allocations:
        if not isinstance(row,dict) or set(row)!={'line_id','parts'}:raise ValueError('Invalid allocation row')
        line=row['line_id'];integer(line,1,2**63-1)
        if line not in source or line in seen:raise ValueError('Unknown or duplicate line')
        seen.add(line);account,signed=source[line];parts=row['parts']
        if not isinstance(parts,list) or not parts or len(parts)>len(ids)+1:raise ValueError('Invalid allocation parts')
        parts_count+=len(parts)
        if parts_count>MAX_PARTS:raise ValueError('Allocation exceeds bound')
        total=0;used=set()
        for part in parts:
            if not isinstance(part,dict) or set(part)!={'university_id','amount_kobo'}:raise ValueError('Invalid allocation part')
            uni=part['university_id'];amount=part['amount_kobo'];integer(amount,1,MAX_KOBO)
            if uni is not None and (type(uni) is not int or uni not in ids):raise ValueError('Unknown university')
            if uni in used:raise ValueError('Duplicate university on journal line')
            used.add(uni);total+=amount
            target=totals.setdefault(uni,{'revenue_kobo':0,'expenses_kobo':0})
            key='revenue_kobo' if account in REVENUE else 'expenses_kobo'
            target[key]+=amount if signed>0 else -amount
        if total!=abs(signed):raise ValueError('Allocation must conserve each journal line')
    if seen!=set(source):raise ValueError('Incomplete journal allocation')
    result=[]
    for uni,data in sorted(totals.items(),key=lambda x:(x[0] is None,x[0] or 0)):
        net=data['revenue_kobo']-data['expenses_kobo'];integer(net,-MAX_KOBO,MAX_KOBO)
        result.append({'university_id':uni,**data,'accounting_surplus_kobo':net,
            'candidate_pool_before_approved_reserve_kobo':None if uni is None else profit_pool(net,0,2500)['pool_kobo']})
    return {'rows':result,'all_lines_attributed':None not in totals,'line_count':len(source),
        'allocation_parts':parts_count,'basis':'journal_accounting_review_not_settled_eligible_profit',
        'payout_authorized':False,'money_moved':False}


def bank_subscription_attribution(expected, snapshots, start, end):
    """Reconcile an independently enumerated bank-backed subscription universe.

    Not a profit calculation. Net bank receipts are never silently reduced by
    gross refunds (some are already included in provider settlement deductions).
    Missing or inconsistent snapshots prevent totals from being displayed.
    """
    if not isinstance(expected,(list,tuple)) or not isinstance(snapshots,(list,tuple)) or len(expected)>MAX_LINES or len(snapshots)>MAX_LINES:
        raise ValueError('Bounded bank settlement inventory required')
    keys={}
    for provider,source,settlement in expected:
        if provider not in ('paystack','opay','google'):raise ValueError('Unknown provider')
        integer(source,1,2**63-1);integer(settlement,1,2**63-1)
        key=(provider,source)
        if key in keys:raise ValueError('Duplicate canonical payment')
        keys[key]=settlement
    seen=set();totals={}
    for r in snapshots:
        key=(r['provider'],r['source_id']);integer(r['source_id'],1,2**63-1);integer(r['settlement_id'],1,2**63-1)
        if key in seen or keys.get(key)!=r['settlement_id']:raise ValueError('Snapshot not bound to canonical bank settlement')
        seen.add(key)
        bank=r['bank_at'];member=r['membership_verified_at'];uni=r['university_id'];verified=r['campus_attribution_verified']
        if not isinstance(bank,datetime) or bank.utcoffset() is None or not start<=bank<end:raise ValueError('Bank receipt outside month')
        if verified is True:
            integer(uni,1,2**63-1)
            if not isinstance(member,datetime) or member.utcoffset() is None or member>bank:raise ValueError('Historical university evidence invalid')
        elif verified is not False or uni is not None or member is not None:raise ValueError('Unverified attribution must be unassigned')
        gross=r['gross_kobo'];net=r['net_kobo'];integer(gross,1,MAX_KOBO);integer(net,1,gross)
        bucket=totals.setdefault(uni,{'university_id':uni,'payments':0,'gross_kobo':0,'bank_net_kobo':0})
        bucket['payments']+=1;bucket['gross_kobo']+=gross;bucket['bank_net_kobo']+=net
        integer(bucket['gross_kobo'],1,MAX_KOBO)
    if seen!=set(keys):raise ValueError('Missing canonical settlement snapshots; capture or reconcile before reporting')
    return {'basis':'bank_backed_subscription_receipts_only_not_profit', 'rows':sorted(totals.values(),key=lambda r:(r['university_id'] is None,r['university_id'] or 0)), 'payment_count':len(keys),'all_receipts_attributed':None not in totals,'payout_authorized':False,'money_moved':False}


def commercial_journal_attribution(lines, witnesses):
    """Exact earned commercial revenue/refund journal inventory, not profit.

    A referral appointment's institution is evidence of referral provenance,
    not proof that the commercial service belongs to that university.
    Keep it separate from the unassigned eligible-profit attribution.
    """
    if not isinstance(lines,(list,tuple)) or not isinstance(witnesses,(list,tuple)) or len(lines)>MAX_LINES or len(witnesses)>MAX_LINES:
        raise ValueError('Bounded commercial journal inventory required')
    expected={}
    for line,journal,debit,credit in lines:
        integer(line,1,2**63-1);integer(journal,1,2**63-1);integer(debit,0,MAX_KOBO);integer(credit,0,MAX_KOBO)
        if line in expected or bool(debit)==bool(credit):raise ValueError('Invalid commercial journal line')
        expected[line]=(journal,debit,credit)
    seen=set();sources=set();totals={};out=[]
    for w in witnesses:
        if set(w)!={'line_id','journal_id','kind','source_id','agreement_id','referral_university_id','amount_kobo'}:raise ValueError('Invalid commercial source witness')
        line=w['line_id'];journal=w['journal_id'];source=w['source_id'];agreement=w['agreement_id'];uni=w['referral_university_id'];amount=w['amount_kobo'];kind=w['kind']
        for ident in (line,journal,source,agreement,uni):integer(ident,1,2**63-1)
        integer(amount,1,MAX_KOBO)
        if kind not in ('earned','refund') or line in seen or (kind,source) in sources:raise ValueError('Duplicate or invalid commercial source')
        if expected.get(line)!=(journal,amount if kind=='refund' else 0,amount if kind=='earned' else 0):raise ValueError('Commercial source does not reconcile to exact journal line')
        seen.add(line);sources.add((kind,source))
        row=totals.setdefault(uni,{'referral_university_id':uni,'earned_kobo':0,'refund_kobo':0})
        key='earned_kobo' if kind=='earned' else 'refund_kobo';row[key]+=amount;integer(row[key],0,MAX_KOBO)
        out.append(dict(w))
    if seen!=set(expected):raise ValueError('Unresolved commercial journal source; no incomplete total displayed')
    return {'basis':'earned_commercial_journal_by_referral_provenance_not_eligible_profit','rows':sorted(totals.values(),key=lambda r:r['referral_university_id']), 'sources':sorted(out,key=lambda r:r['line_id']), 'unassigned_eligible_profit_attribution':True,'payout_authorized':False,'money_moved':False}


def cost_evidence_inventory(lines, witnesses):
    """Every expense line is accounted for; distinguish evidence from unresolved.

    An actual cost or tax assessment is not automatically attributable to a
    university. Bank payment of previously assessed tax is not a second expense.
    """
    if not isinstance(lines,(list,tuple)) or not isinstance(witnesses,(list,tuple)) or len(lines)>MAX_LINES or len(witnesses)>MAX_LINES:raise ValueError('Bounded expense inventory required')
    expected={}
    for ident,account,debit,credit in lines:
        integer(ident,1,2**63-1);integer(debit,0,MAX_KOBO);integer(credit,0,MAX_KOBO)
        if ident in expected or account not in EXPENSES or bool(debit)==bool(credit):raise ValueError('Invalid expense journal line')
        expected[ident]=(account,debit-credit)
    seen=set();rows=[];totals={};resolved=set()
    for w in witnesses:
        if set(w)!={'line_id','account','signed_kobo','source_kind','source_id'}:raise ValueError('Invalid expense witness')
        ident=w['line_id'];account=w['account'];amount=w['signed_kobo'];kind=w['source_kind'];source=w['source_id'];integer(ident,1,2**63-1);integer(amount,-MAX_KOBO,MAX_KOBO)
        if ident in seen or expected.get(ident)!=(account,amount):raise ValueError('Expense evidence does not match journal')
        if kind=='unresolved':
            if source is not None:raise ValueError('Unresolved evidence cannot claim a source')
        else:
            from cwic.finance_rules053 import EXPENSE_ACCOUNTS
            integer(source,1,2**63-1)
            rewards={'reward_ledger_accrual','reward_ledger_reversal','replacement_pool_accrual','replacement_pool_reversal'}
            if kind in rewards:
                direction='accrual' if kind.endswith('_accrual') else 'reversal'
                identity=('reward_'+direction,source)
                valid=account=='commission_expense' and (amount>0 if direction=='accrual' else amount<0)
            else:
                identity=(kind,source)
                valid=amount>0 and ((kind=='recorded_bank_expense' and account in EXPENSE_ACCOUNTS) or (kind=='commercial_direct_cost' and account=='commercial_direct_cost_expense') or (kind=='tax_assessment' and account=='tax_expense'))
            if identity in resolved or not valid:raise ValueError('Invalid or duplicate verified expense source')
            resolved.add(identity)
        seen.add(ident);rows.append(dict(w));target=totals.setdefault(account,{'account':account,'evidenced_kobo':0,'unresolved_kobo':0});key='unresolved_kobo' if kind=='unresolved' else 'evidenced_kobo';target[key]+=amount;integer(target[key],-MAX_KOBO,MAX_KOBO)
    if seen!=set(expected):raise ValueError('Incomplete expense inventory')
    return {'rows':sorted(totals.values(),key=lambda r:r['account']),'sources':sorted(rows,key=lambda r:r['line_id']),'unresolved_line_count':sum(r['source_kind']=='unresolved' for r in rows),'replacement_pool_net_kobo':sum(r['signed_kobo'] for r in rows if r['source_kind'].startswith('replacement_pool_')),'other_reward_ledger_net_kobo':sum(r['signed_kobo'] for r in rows if r['source_kind'].startswith('reward_ledger_')),'basis':'expense_journal_evidence_not_approved_university_allocation','payout_authorized':False,'money_moved':False}
