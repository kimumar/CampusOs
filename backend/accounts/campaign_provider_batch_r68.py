"""Independent Paystack batch verification, using documented list endpoints.
An adjusted or mixed-merchant payout is never guessed from a gross difference.
"""
from .campaign_settlement_rules_r67 import allocation
from .business_rules_m09 import integer
from cwic.provider_rules055l import COMMERCIAL_REF


def normalize(batch,rows,*,allow_subscriptions=False,allow_deductions=False):
    from .payment_guard034 import REFERENCE
    if not isinstance(batch,dict) or batch.get('domain')!='live' or batch.get('status')!='success' or batch.get('currency')!='NGN' or (not allow_deductions and batch.get('deductions') not in (None,[],0)):raise ValueError('Adjusted or non-live settlement requires separate reconciliation')
    ident=integer(batch.get('id'),1,2**63-1);gross=integer(batch.get('total_processed'),0 if allow_deductions else 1);fee=integer(batch.get('total_fees'),0,max(0,gross-1));net=integer(batch.get('effective_amount'),-10**12 if allow_deductions else 1,10**12)
    deducted=gross-fee-net
    if (deducted<0 or (deducted and not allow_deductions) or (deducted and batch.get('deductions') in (None,[],0)) or batch.get('total_amount')!=net or not (0 if allow_deductions and gross==0 else 1)<=len(rows)<=500):raise ValueError('Settlement totals do not reconcile')
    refs={}
    for row in rows:
        ref=row.get('reference')
        if not isinstance(ref,str) or not (COMMERCIAL_REF.fullmatch(ref) or (allow_subscriptions and REFERENCE.fullmatch(ref))) or ref in refs or row.get('currency')!='NGN':raise ValueError('Mixed or duplicate settlement transactions')
        refs[ref]=integer(row.get('amount'),1)
    if sum(refs.values())!=gross:raise ValueError('Incomplete settlement transaction list')
    return {'id':ident,'gross':gross,'fee':fee,'net':net,'transactions':refs,**({'deducted':deducted} if deducted else {})}


def readback(settlement_id,*,allow_subscriptions=False,allow_deductions=False,occurred_at=None):
    from django.conf import settings
    from .paystack_reconcile035 import pages
    integer(settlement_id,1,2**63-1)
    if not getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'):raise ValueError('Live readback unavailable')
    params={'status':'success','subaccount':'none'}
    if occurred_at is not None:
        from datetime import timedelta,timezone
        if occurred_at.tzinfo is None:raise ValueError('Timezone-aware reviewed settlement date required')
        at=occurred_at.astimezone(timezone.utc)
        params.update({'from':(at-timedelta(days=15)).isoformat(),'to':(at+timedelta(days=16)).isoformat()})
    matches=[b for b in pages('settlement',params,limit=5) if b.get('id')==settlement_id]
    if len(matches)!=1:raise ValueError('Exact provider settlement not found in bounded readback')
    return normalize(matches[0],list(pages('settlement/'+str(settlement_id)+'/transactions',limit=5)),allow_subscriptions=allow_subscriptions,allow_deductions=allow_deductions)


def match(snapshot,receipts,bank_net,*,deductions=()):
    """Only a whole, unadjusted settlement with complete commercial receipt coverage."""
    integer(bank_net,-10**12,10**12)
    refs={};fee=0
    for receipt in receipts:
        ref=receipt['reference'];gross=receipt['gross_kobo'];f=allocation(gross,receipt['fee_kobo'],0,gross)
        if ref in refs:raise ValueError('Duplicate verified receipt')
        refs[ref]=gross;fee+=f
    from .provider_deduction_rules_r72 import exact_deductions
    exact_deductions(snapshot,deductions)
    if refs!=snapshot['transactions'] or fee!=snapshot['fee'] or bank_net!=snapshot['net'] or sum(refs.values())!=snapshot['gross']:raise ValueError('Provider batch does not match exact bank credit and receipt list')
    return True


def no_loss(snapshot,reference,gross):
    return (snapshot.get('reference')==reference and snapshot.get('gross_kobo')==gross and snapshot.get('status')=='resolved' and snapshot.get('resolution')=='declined' and type(snapshot.get('amount_kobo')) is int and snapshot['amount_kobo']==0 and not snapshot.get('linked_dispute') and not snapshot.get('final_review'))


