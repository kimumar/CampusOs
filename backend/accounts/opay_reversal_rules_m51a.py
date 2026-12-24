"""Internal owner-reviewed reversal evidence, not a merchant endpoint/schema."""
from datetime import datetime
import hashlib
import re
from .opay_contract_m51a import ORDER


def reviewed_reversal(binding, success, *, order, case_id, kind, amount, occurred_at,
                      verified_at, report_digest, clearing_digest):
    if binding.get('environment') != 'live' or not isinstance(order,str) or not ORDER.fullmatch(order) or success != {**binding,'order':order,'status':'SUCCESS','voided':False}:
        raise ValueError('Original independently verified live order required')
    if not isinstance(case_id,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,120}',case_id) or kind not in ('refund','chargeback'):
        raise ValueError('Final refund or lost dispute identity required')
    if type(amount) is not int or not 0 < amount <= binding['amount_kobo']:
        raise ValueError('Invalid reversal amount')
    if any(not isinstance(t,datetime) or t.utcoffset() is None for t in (occurred_at,verified_at)) or occurred_at < verified_at:
        raise ValueError('Reversal predates verified payment')
    if any(not isinstance(d,str) or not re.fullmatch('[0-9a-f]{64}',d) for d in (report_digest,clearing_digest)) or report_digest==clearing_digest:
        raise ValueError('Separate final provider case and independent clearing evidence required')
    reference='opay-reversal:'+hashlib.sha256((binding['merchant']+':'+case_id).encode()).hexdigest()
    return {'reference':reference,'payment':binding['payment'],'payment_reference':binding['reference'],
            'account':binding['account'],'merchant':binding['merchant'],'order':order,'case_id':case_id,
            'kind':kind,'amount_kobo':amount,'occurred_at':occurred_at.isoformat(),
            'report_evidence':report_digest,'clearing_evidence':clearing_digest}


def reviewed_commercial_reversal(binding, success, *, order, case_id, kind, amount, occurred_at, paid_at, bank_at, bank_amount, report_digest, bank_digest, credit_digests, allow_m15=False):
    """Internal reviewed single-debit contract; not an OPay response schema."""
    if binding.get('provider')!='opay' or binding.get('route') not in (('direct','m15') if allow_m15 is True else ('direct',)) or type(binding.get('invoice')) is not int or binding['invoice']<=0 or not binding.get('campaign') or 'payment' in binding:
        raise ValueError('Direct commercial invoice required')
    if success!={**binding,'order':order,'status':'SUCCESS','voided':False}:raise ValueError('Original commercial order mismatch')
    # Reuse the subscription identity, chronology and amount rules, with the
    # invoice as the internal identifier only; never fabricate a payment row.
    r=reviewed_reversal({**binding,'payment':binding['invoice']},{**success,'payment':binding['invoice']},order=order,case_id=case_id,kind=kind,amount=amount,occurred_at=occurred_at,verified_at=paid_at,report_digest=report_digest,clearing_digest=bank_digest)
    if type(bank_amount) is not int or bank_amount!=-amount or not isinstance(bank_at,datetime) or bank_at.utcoffset() is None or bank_at<occurred_at:
        raise ValueError('Exact separate final reversal bank debit required')
    if report_digest in credit_digests or bank_digest in credit_digests:raise ValueError('Credit and reversal evidence must be distinct')
    # Same merchant/case global event key as subscription reversal; collision
    # across financial domains fails closed. Short case token fits existing DB.
    token='opay_'+r['reference'].split(':')[1][:32]
    return {'review_key':r['reference'],'case_token':token,'case_kind':'refund' if kind=='refund' else 'dispute','kind':kind,'case_id':case_id,'campaign':binding['campaign'],'invoice':binding['invoice'],'reference':binding['reference'],'merchant':binding['merchant'],'account':binding['account'],'order':order,'gross_kobo':binding['amount_kobo'],'amount_kobo':amount,'occurred_at':occurred_at.isoformat(),'report_evidence':report_digest,'bank_evidence':bank_digest}


def reviewed_sponsor_reversal(binding,success,*,order,case_id,kind,allocation,amount,occurred_at,funded_at,bank_at,bank_amount,report_digest,bank_digest,credit_digests):
    """Internal reviewed evidence; no provider endpoint or refund policy assumed."""
    if binding.get('provider')!='opay' or any(type(binding.get(k)) is not int or binding[k]<=0 for k in ('agreement','invoice','sponsor')) or binding.get('account')!=f"sponsor-{binding['sponsor']}" or 'payment' in binding or 'campaign' in binding or allocation not in ('unused','consumed'):
        raise ValueError('Exact standalone sponsorship binding required')
    if success!={**binding,'order':order,'status':'SUCCESS','voided':False}:raise ValueError('Original sponsorship order mismatch')
    # Reuse shared global merchant/case identity; agreement is an internal ID,
    # not a fabricated subscription payment.
    r=reviewed_reversal({**binding,'payment':binding['agreement']},{**success,'payment':binding['agreement']},order=order,case_id=case_id,kind=kind,amount=amount,occurred_at=occurred_at,verified_at=funded_at,report_digest=report_digest,clearing_digest=bank_digest)
    if type(bank_amount) is not int or bank_amount!=-amount or not isinstance(bank_at,datetime) or bank_at.utcoffset() is None or bank_at<occurred_at:raise ValueError('Exact standalone reversal bank debit required')
    if report_digest in credit_digests or bank_digest in credit_digests:raise ValueError('Independent reversal evidence required')
    return {'review_key':r['reference'],'case_id':case_id,'kind':kind,'allocation':allocation,'agreement':binding['agreement'],'sponsor':binding['sponsor'],'invoice':binding['invoice'],'reference':binding['reference'],'account':binding['account'],'merchant':binding['merchant'],'order':order,'gross_kobo':binding['amount_kobo'],'amount_kobo':amount,'occurred_at':occurred_at.isoformat(),'report_evidence':report_digest,'bank_evidence':bank_digest}
