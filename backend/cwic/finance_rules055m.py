"""Exact-money, conservative finance rules, independent of database and providers."""
import hashlib
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import timezone


def money(n, *, signed=False):
    if type(n) is not int or abs(n)>10**14 or (not signed and n<=0):
        raise ValueError('Invalid integer kobo amount')
    return n


def statement_proof(opening, closing, movements, ledger_opening, ledger_closing):
    for n in (opening,closing,movements,ledger_opening,ledger_closing):
        money(n,signed=True)
    return {'external_opening_kobo':opening,'external_closing_kobo':closing,
            'statement_movement_kobo':movements,
            'statement_difference_kobo':closing-opening-movements,
            'opening_difference_kobo':opening-ledger_opening,
            'closing_difference_kobo':closing-ledger_closing,
            'matches':closing-opening==movements and opening==ledger_opening and closing==ledger_closing}


def statement_digest(rows):
    h=hashlib.sha256()
    for fingerprint,amount in rows:
        if not re.fullmatch(r'[0-9a-f]{64}',fingerprint):raise ValueError('Invalid statement fingerprint')
        money(amount,signed=True)
        h.update(json.dumps([fingerprint,amount],separators=(',',':')).encode()+b'\n')
    return h.hexdigest()


def movement_lines(kind, amount):
    """No disposal or speculative asset valuation; use documented cost only."""
    money(amount,signed=True)
    if kind=='capital_contribution' and amount>0:return [('bank',amount,0),('owner_capital',0,amount)]
    if kind=='owner_withdrawal' and amount<0:return [('owner_drawings',-amount,0),('bank',0,-amount)]
    if kind=='equipment_purchase' and amount<0:return [('equipment_cost',-amount,0),('bank',0,-amount)]
    if kind=='tax_payment' and amount<0:return [('tax_payable',-amount,0),('bank',0,-amount)]
    if kind=='commission_recovery' and amount>0:return [('bank',amount,0),('partner_receivable',0,amount)]
    raise ValueError('Movement type or direction not supported')


def fx_conversion(currency, original_major, rate):
    if not isinstance(currency,str) or not re.fullmatch('[A-Z]{3}',currency) or currency=='NGN':raise ValueError('Foreign currency code required')
    if not isinstance(original_major,str) or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,6})?',original_major):raise ValueError('Invalid original amount')
    if not isinstance(rate,str) or not re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,8})?',rate):raise ValueError('Invalid documented NGN conversion rate')
    a,r=Decimal(original_major),Decimal(rate)
    if a<=0 or r<=0:raise ValueError('Positive amount and rate required')
    return money(int((a*r*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP)))


def receipt_candidates(text):
    """Only identify explicit NGN total lines. No automatic amount or supplier approval."""
    if not isinstance(text,str) or len(text)>50000:raise ValueError('Receipt text exceeds safe limit')
    values=set()
    for line in text.splitlines():
        m=re.fullmatch(r'\s*(?:grand total|total paid|amount paid|total due|total)\s*[:=]?\s*(?:NGN|₦)\s*([0-9][0-9,]{0,15}(?:\.[0-9]{1,2})?)\s*',line,re.I)
        if m:
            s=m.group(1)
            if ',' in s and not re.fullmatch(r'[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{1,2})?',s):continue
            n=int(Decimal(s.replace(',',''))*100)
            if 0<n<=10**14:values.add(n)
    return sorted(values)[:20]


def verify_transfer(data, reference, recipient, amount):
    money(amount)
    if not re.fullmatch(r'[a-zA-Z0-9_-]{8,80}',reference or '') or not re.fullmatch(r'RCP_[A-Za-z0-9]{4,80}',recipient or ''):raise ValueError('Invalid transfer identity')
    if not isinstance(data,dict):raise ValueError('Invalid provider response')
    target=data.get('recipient');target=target.get('recipient_code') if isinstance(target,dict) else None
    if (data.get('domain'),data.get('reference'),data.get('currency'),data.get('status'),target)!=('live',reference,'NGN','success',recipient) or type(data.get('amount')) is not int or data['amount']!=amount:
        raise ValueError('Provider transfer is not an independently confirmed exact match')
    ident=data.get('id')
    if type(ident) is not int or ident<=0:raise ValueError('Missing provider transfer ID')
    return {'provider_id':ident,'reference':reference,'recipient_code':recipient,'amount_kobo':amount,'status':'success'}


def posting_date(economic, requested, latest, closed_before, now):
    dates=[d for d in (economic,requested,latest,closed_before,now) if d is not None]
    if any(d.tzinfo is None or d.utcoffset() is None for d in dates):raise ValueError('Timezone required')
    posted=requested if requested is not None else economic
    if posted<economic or posted>now or (latest and posted<latest) or (closed_before and posted<closed_before):raise ValueError('Explicit open-period posting date required')
    return posted


def deducted_settlement_lines(gross,fee,net,deductions):
    money(gross)
    if any(type(v) is not int or v<0 for v in (fee,net,deductions)) or gross!=fee+net+deductions or net+fee<=0:
        raise ValueError('Gross must equal fees, net and independently posted deductions')
    return ([('bank',net,0)] if net else [])+([('processing_expense',fee,0)] if fee else [])+[('provider_clearing',0,gross-deductions)]
