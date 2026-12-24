"""Read-only provider settlement proposals; never auto-post bank receipts.
Source: https://paystack.com/docs/api/settlement/ . Provider totals with deductions or
mixed merchant transactions are exceptions, not estimated Campus Walk settlements.
"""
from .finance_rules053 import settlement_lines

def normalize_settlement(batch,rows):
    if not isinstance(batch,dict) or batch.get('domain')!='live' or batch.get('status')!='success' or batch.get('currency')!='NGN' or type(batch.get('id')) is not int or batch['id']<=0 or batch.get('deductions') not in (None,[],0):raise ValueError('Settlement requires review')
    gross,fee,net=(batch.get(k) for k in ('total_processed','total_fees','effective_amount'))
    settlement_lines(gross,fee,net)
    if batch.get('total_amount')!=net or not 1<=len(rows)<=500:raise ValueError('Incomplete or adjusted settlement')
    from accounts.payment_guard034 import REFERENCE
    amounts={}
    for row in rows:
        if not isinstance(row,dict) or row.get('currency')!='NGN' or not isinstance(row.get('reference'),str) or not REFERENCE.fullmatch(row['reference']) or type(row.get('amount')) is not int or row['amount']<=0 or row['reference'] in amounts:raise ValueError('Mixed or duplicate settlement rows')
        amounts[row['reference']]=row['amount']
    if sum(amounts.values())!=gross:raise ValueError('Settlement gross differs from transaction list')
    return {'id':batch['id'],'gross_kobo':gross,'fee_kobo':fee,'net_kobo':net,'transactions':amounts}

def proposals():
    from accounts.paystack_reconcile035 import pages
    from accounts.models import SubscriptionPayment
    from .models import BankSettlementPayment,PaymentReversal055k
    result={'proposals':[],'review_required':0,'examined':0}
    for batch in pages('settlement',{'status':'success'},limit=2):
        if result['examined']>=10:break
        result['examined']+=1
        try:
            if type(batch.get('id')) is not int or batch['id']<=0:raise ValueError('Invalid settlement')
            data=normalize_settlement(batch,list(pages('settlement/'+str(batch['id'])+'/transactions',limit=5)))
            refs=data.pop('transactions')
            rows=list(SubscriptionPayment.objects.filter(verified=True,verified_at__isnull=False,external_reference__in=refs).values('pk','external_reference','amount_ngn'))
            if {r['external_reference']:r['amount_ngn']*100 for r in rows}!=refs:raise ValueError('Payment mismatch')
            ids=[r['pk'] for r in rows]
            if BankSettlementPayment.objects.filter(payment_id__in=ids).exists() or PaymentReversal055k.objects.filter(payment_id__in=ids).exists():raise ValueError('Previously matched or reversed payments')
            result['proposals'].append({**data,'payment_references':sorted(refs),'status':'requires_bank_reference_and_review'})
        except (ValueError,KeyError,TypeError):result['review_required']+=1
    return result
