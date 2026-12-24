"""Strict same-currency Play earnings CSV decoder; does not authorize cash.
Unsupported adjustments/rebills/FX require review, never silently ignored.
"""
import csv, io, re
from .google_itemised_rules_r46 import FIELDS, snapshot
from .commerce_rules_m01 import PRODUCT, PACKAGE, BASE_PLAN

HEADERS={'Description','Transaction Type','Package ID','Product Type','SKU ID','Buyer Currency','Amount (Buyer Currency)','Merchant Currency','Amount (Merchant Currency)'}
TYPES={'Charge':('gross_kobo',1),'Google fee':('fee_kobo',-1),'Tax':('tax_kobo',-1),'Charge refund':('refund_kobo',-1),'Google fee refund':('fee_credit_kobo',1),'Tax refund':('refund_tax_kobo',1)}


def kobo(value):
    if not isinstance(value,str) or not re.fullmatch(r'-?\d{1,12}(?:\.\d{1,2})?',value):raise ValueError('Exact decimal currency amount required')
    from decimal import Decimal
    return int(Decimal(value)*100)


def _parse(data):
    if not isinstance(data,bytes) or not 0<len(data)<=5_000_000:raise ValueError('Bounded earnings CSV required')
    text=data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
    reader=csv.DictReader(io.StringIO(text,newline=''),strict=True)
    if not reader.fieldnames or len(set(reader.fieldnames))!=len(reader.fieldnames) or not HEADERS.issubset(reader.fieldnames):raise ValueError('Unexpected earnings CSV headers')
    result={}
    for i,row in enumerate(reader,1):
        if i>20000 or None in row or any(v is None for v in row.values()):raise ValueError('Malformed or oversized earnings CSV')
        if row['Package ID']!=PACKAGE or row['Product Type']!='Subscription' or row['SKU ID']!=PRODUCT or row.get('Base Plan or Purchase Option ID',BASE_PLAN) not in ('',BASE_PLAN):raise ValueError('Report contains unsupported app, product or plan')
        oid=row['Description'];kind=row['Transaction Type']
        if not re.fullmatch(r'GPA\.[A-Za-z0-9.\-]{1,100}',oid) or kind not in TYPES:raise ValueError('Unsupported order or adjustment type')
        if row['Buyer Currency']!='NGN' or row['Merchant Currency']!='NGN':raise ValueError('FX report requires review')
        buyer=kobo(row['Amount (Buyer Currency)']);merchant=kobo(row['Amount (Merchant Currency)'])
        if buyer!=merchant:raise ValueError('Same currency amount mismatch')
        field,sign=TYPES[kind]
        if kind=='Tax' and merchant>0 and row.get('Refund Type') in ('Full','Partial'):field,sign='refund_tax_kobo',1
        if merchant*sign<0:raise ValueError('Unexpected transaction sign')
        values=result.setdefault(oid,dict.fromkeys(FIELDS,0));values[field]+=merchant*sign;values['net_kobo']+=merchant
    if not result or len(result)>500:raise ValueError('Bounded nonempty order batch required')
    return result


def parse(data):
    try:return _parse(data)
    except (csv.Error,UnicodeError) as exc:raise ValueError('Malformed earnings CSV') from exc


def cumulative(previous,delta):
    return snapshot({k:(previous or {}).get(k,0)+delta[k] for k in FIELDS})
