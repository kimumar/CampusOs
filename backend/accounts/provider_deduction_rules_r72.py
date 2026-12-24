"""Only explicit, independently read-back, fully deducted refund links are usable.
A net difference alone never identifies a case. Provider examples may omit the link.
"""
from cwic.provider_rules055l import positive_id

def link(refund,case_id,batch_id,amount):
    if not isinstance(refund,dict):raise ValueError('Invalid refund readback')
    if positive_id(refund.get('id'))!=case_id or refund.get('domain')!='live' or refund.get('currency')!='NGN' or refund.get('status')!='processed' or refund.get('dispute') is not None or type(refund.get('settlement')) is not int or refund['settlement']!=batch_id or refund.get('fully_deducted') is not True or type(refund.get('deducted_amount')) is not int or refund['deducted_amount']!=amount or refund.get('amount')!=amount:raise ValueError('Exact explicit provider refund-to-settlement link required')
    return {'id':case_id,'settlement':batch_id,'amount':amount}

def exact_deductions(snapshot,rows):
    seen=set();total=0
    for row in rows:
        ident=positive_id(row['id']);amount=positive_id(row['amount'])
        key=(row.get('kind','refund'),ident)
        if key in seen or row['settlement']!=snapshot['id']:raise ValueError('Duplicate or unrelated refund link')
        seen.add(key);total+=amount
    if total!=snapshot.get('deducted',0) or snapshot['gross']-snapshot['fee']-total!=snapshot['net']:raise ValueError('Unattributed provider settlement difference')
    return True
