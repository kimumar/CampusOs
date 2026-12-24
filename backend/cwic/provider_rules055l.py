"""Minimal provider metadata only; signed notifications are not final financial proof."""
import hashlib,hmac,json,re
from datetime import datetime
EVENTS={'refund.pending','refund.processing','refund.processed','refund.failed','refund.needs-attention','charge.dispute.create','charge.dispute.remind','charge.dispute.resolve'}
REF=re.compile(r'cw_[a-f0-9]{32}\Z')
COMMERCIAL_REF=re.compile(r'cwc_[a-f0-9]{32}\Z')
def positive_id(value):
    if type(value) is not int or not 0<value<2**63:raise ValueError('Invalid provider ID')
    return value

def signed_event(body,signature,secret,*,commercial=False):
    if not secret or not isinstance(body,bytes) or len(body)>32768 or not isinstance(signature,str) or not re.fullmatch('[a-fA-F0-9]{128}',signature):raise PermissionError('Invalid signature or size')
    if not hmac.compare_digest(hmac.new(secret.encode(),body,hashlib.sha512).hexdigest(),signature.lower()):raise PermissionError('Invalid signature')
    payload=json.loads(body)
    if not isinstance(payload,dict):raise ValueError('Invalid event envelope')
    event=payload.get('event')
    if not isinstance(event,str) or event not in EVENTS:return None
    data=payload.get('data')
    if not isinstance(data,dict):raise ValueError('Invalid event data')
    kind='refund' if event.startswith('refund.') else 'dispute'
    digest=hashlib.sha256(body).hexdigest()
    if kind=='refund' and data.get('id') is None:
        ref=data.get('transaction_reference')
        if not isinstance(ref,str):raise ValueError('Refund transaction reference missing')
        if not REF.fullmatch(ref) and not (commercial and COMMERCIAL_REF.fullmatch(ref)):return None
        return 'refund_lookup',ref,event,digest
    return kind,positive_id(data.get('id')),event,digest

def normalize_provider(kind,ident,data,tx,*,commercial=False):
    if kind not in {'refund','dispute'} or not isinstance(data,dict) or not isinstance(tx,dict):raise ValueError('Invalid provider response')
    if positive_id(data.get('id'))!=ident or data.get('domain')!='live' or tx.get('domain')!='live' or tx.get('currency')!='NGN':raise ValueError('Live NGN provider identity required')
    link=data.get('transaction');link=link.get('id') if isinstance(link,dict) else link
    if positive_id(link)!=positive_id(tx.get('id')):raise ValueError('Transaction mismatch')
    ref=tx.get('reference'); gross=tx.get('amount')
    if not isinstance(ref,str) or not (COMMERCIAL_REF if commercial else REF).fullmatch(ref) or type(gross) is not int or gross<=0:raise ValueError('Not a Campus Walk transaction')
    status=data.get('status');resolution=data.get('resolution');amount=data.get('amount' if kind=='refund' else 'refund_amount')
    if not isinstance(status,str) or not re.fullmatch('[a-zA-Z_-]{1,40}',status):raise ValueError('Unknown provider status')
    if resolution is not None and (not isinstance(resolution,str) or not re.fullmatch('[a-zA-Z_-]{1,40}',resolution)):raise ValueError('Unknown resolution')
    if amount is not None and (type(amount) is not int or not 0<=amount<=gross):raise ValueError('Invalid provider amount')
    if data.get('currency') not in (None,'NGN'):raise ValueError('Currency mismatch')
    # Refunds linked to disputes are a single economic event; do not count both.
    disputed=kind=='refund' and data.get('dispute') is not None
    final=kind=='refund' and status=='processed' and not disputed or kind=='dispute' and status=='resolved' and resolution=='merchant-accepted'
    time=data.get('refunded_at' if kind=='refund' else 'resolvedAt')
    occurred=None
    if final and isinstance(time,str):
        occurred=datetime.fromisoformat(time.replace('Z','+00:00'))
        if occurred.tzinfo is None or occurred.utcoffset() is None:raise ValueError('Missing provider timestamp offset')
    return {'reference':ref,'gross_kobo':gross,'amount_kobo':amount,'status':status,'resolution':resolution or '', 'final_review':bool(final and amount and occurred and data.get('currency')=='NGN'),'occurred_at':occurred.isoformat() if occurred else None,'linked_dispute':disputed}
