"""Exact integer-kobo reversal and bank-flow policy. No external money movement."""
from collections import defaultdict

def reversal_parts(gross, prior, amount, recognized, reward, reward_reversed):
    vals=(gross,prior,amount,recognized,reward,reward_reversed)
    if any(type(v) is not int or v<0 for v in vals) or not gross or not amount or prior+amount>gross or recognized>gross-prior or reward_reversed!=reward*prior//gross:
        raise ValueError('Invalid reversal totals')
    # Reduce already recognized revenue proportionately; the rest is a release of deferred revenue.
    after=gross-prior-amount
    earned=recognized-recognized*after//(gross-prior)
    commission=reward*(prior+amount)//gross-reward_reversed
    return earned,amount-earned,commission

def reversal_lines(amount,earned,deferred,commission,paid,clearing):
    if clearing not in {'provider_clearing','bank'} or any(type(v) is not int or v<0 for v in (amount,earned,deferred,commission)) or amount<=0 or earned+deferred!=amount or type(paid) is not bool:
        raise ValueError('Invalid reversal posting')
    lines=[(clearing,0,amount)]
    if earned:lines.append(('subscription_revenue',earned,0))
    if deferred:lines.append(('deferred_revenue',deferred,0))
    if commission:lines.extend([('partner_receivable' if paid else 'partner_payable',commission,0),('commission_expense',0,commission)])
    return lines

def cash_flow(entries):
    """Group by journal, classify only unambiguous direct bank flows."""
    totals=defaultdict(int)
    for lines in entries:
        bank=sum(d-c for a,d,c in lines if a=='bank')
        if not bank:continue
        accounts={a for a,d,c in lines if a!='bank'}
        if accounts and accounts<={'owner_capital','owner_drawings'}:category='financing'
        elif 'equipment_cost' in accounts and accounts<={'equipment_cost','accumulated_depreciation','asset_disposal_gain','asset_disposal_loss'}:category='investing'
        elif accounts and accounts<={'provider_clearing','payout_clearing','partner_payable','student_referral_payable','ambassador_payable','partner_receivable','ambassador_receivable','deferred_revenue','subscription_revenue','commercial_revenue','commission_expense','processing_expense','hosting_expense','api_expense','marketing_expense','software_expense','professional_expense','office_expense','other_expense','tax_payable','tax_expense','commercial_direct_cost_expense','subscription_discount_expense'}:category='operating'
        else:category='unclassified'
        totals[category+'_in_kobo' if bank>0 else category+'_out_kobo']+=abs(bank)
    result={k:totals[k] for c in ('operating','financing','investing','unclassified') for k in (c+'_in_kobo',c+'_out_kobo')}
    result['net_kobo']=sum(v if k.endswith('_in_kobo') else -v for k,v in result.items())
    result['classification_complete']=not (result['unclassified_in_kobo'] or result['unclassified_out_kobo'])
    return result
