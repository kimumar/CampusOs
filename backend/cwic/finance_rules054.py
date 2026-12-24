"""Bounded bank statement import and explicit ledger-derived statement formulas."""
import csv, hashlib, io, re
from datetime import datetime, timezone
from .finance_rules053 import minor

def bank_rows(raw):
    if not isinstance(raw,bytes) or len(raw)>2_000_000:raise ValueError('CSV exceeds 2 MB')
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''))
    if reader.fieldnames!=['reference','occurred_at','amount_ngn']:raise ValueError('Expected reference,occurred_at,amount_ngn headers')
    rows=[];seen=set()
    for row in reader:
        if len(rows)>=10000 or None in row or any(v is None for v in row.values()):raise ValueError('Invalid or oversized statement')
        ref=row['reference'].strip(); date=datetime.fromisoformat(row['occurred_at'].replace('Z','+00:00')); amount=row['amount_ngn']
        if not 1<=len(ref)<=120 or any(ord(c)<32 for c in ref) or date.tzinfo is None or date.utcoffset() is None:raise ValueError('Invalid reference/date')
        sign=-1 if amount.startswith('-') else 1
        n=sign*minor(amount.removeprefix('-'))
        if not n:raise ValueError('Zero movement not supported')
        date=date.astimezone(timezone.utc);fingerprint=hashlib.sha256(f'{ref}\n{date.isoformat()}\n{n}'.encode()).hexdigest()
        if fingerprint in seen:raise ValueError('Duplicate statement line; verify statement')
        seen.add(fingerprint);rows.append(dict(fingerprint=fingerprint,bank_reference=ref,occurred_at=date,signed_kobo=n))
    if not rows:raise ValueError('Empty statement')
    return rows

def balance_sheet(closing):
    equity=closing['equity_before_earnings_kobo']+closing['surplus_kobo']
    return {'assets_kobo':closing['assets_kobo'],'liabilities_kobo':closing['liabilities_kobo'],'equity_kobo':equity,'difference_kobo':closing['assets_kobo']-closing['liabilities_kobo']-equity,'complete_classification':not closing['unclassified_accounts']}
