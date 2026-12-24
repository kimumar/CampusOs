"""Signed intake, bounded independent GET verification, review only. No money movement."""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from .models import ProviderCase055l
from .provider_rules055l import signed_event,normalize_provider,positive_id,REF,COMMERCIAL_REF

@transaction.atomic
def enqueue(body,signature,secret):
    event=signed_event(body,signature,secret,commercial=True)
    if event is None:return False
    kind,ident,name,digest=event
    row,new=ProviderCase055l.objects.select_for_update().get_or_create(kind=kind,provider_id=str(ident),defaults={'event':name,'event_digest':digest,'next_due':timezone.now()})
    if not new and row.status!='recorded' and row.event_digest!=digest:
        row.event=name;row.event_digest=digest;row.next_due=timezone.now();row.status='queued';row.attempts=0
        row.save(update_fields=['event','event_digest','next_due','status','attempts','updated_at'])
    return True

def refresh(limit=10):
    from accounts.paystack_reconcile035 import get,pages
    from accounts.models import SubscriptionPayment
    if type(limit) is not int or not 1<=limit<=20:raise ValueError('Invalid batch')
    result={'verified':0,'review':0,'retry':0}
    rows=list(ProviderCase055l.objects.filter(next_due__lte=timezone.now()).exclude(status__in=['review','manual','recorded','expanded']).order_by('next_due','pk')[:limit])
    for row in rows:
        try:
            if row.kind=='refund_lookup':
                if COMMERCIAL_REF.fullmatch(row.provider_id):
                    from accounts.campaign_checkout_r66 import verified_reference
                    if not verified_reference(row.provider_id):raise ValueError('Unknown commercial payment')
                elif not REF.fullmatch(row.provider_id) or not SubscriptionPayment.objects.filter(external_reference=row.provider_id,verified=True).exists():raise ValueError('Unknown original payment')
                tx=get('transaction/verify/'+row.provider_id)['data']
                txid=positive_id(tx.get('id'))
                if tx.get('reference')!=row.provider_id or tx.get('domain')!='live' or tx.get('currency')!='NGN':raise ValueError('Original provider transaction mismatch')
                records=list(pages('refund',{'transaction':txid},limit=2))
                if not 1<=len(records)<=20:raise ValueError('Refund list missing or exceeds review budget')
                ids=set()
                for record in records:
                    rid=positive_id(record.get('id'));link=record.get('transaction');link=link.get('id') if isinstance(link,dict) else link
                    if positive_id(link)!=txid or rid in ids:raise ValueError('Refund list mismatch')
                    ids.add(rid)
                with transaction.atomic():
                    current=ProviderCase055l.objects.select_for_update().get(pk=row.pk)
                    if current.event_digest!=row.event_digest:continue
                    for rid in sorted(ids):
                        child,new=ProviderCase055l.objects.select_for_update().get_or_create(kind='refund',provider_id=str(rid),defaults={'event':row.event,'event_digest':row.event_digest,'next_due':timezone.now()})
                        if not new and child.status!='recorded' and child.event_digest!=row.event_digest:
                            child.event=row.event;child.event_digest=row.event_digest;child.next_due=timezone.now();child.status='queued';child.attempts=0;child.save(update_fields=['event','event_digest','next_due','status','attempts','updated_at'])
                    current.status='expanded';current.snapshot={'reference':row.provider_id,'refund_ids':sorted(ids)};current.save(update_fields=['status','snapshot','updated_at'])
                result['verified']+=1;continue
            if row.kind not in {'refund','dispute'}:raise ValueError('Invalid case kind')
            endpoint=row.kind
            data=get(endpoint+'/'+str(positive_id(int(row.provider_id))))['data']
            link=data.get('transaction');ident=positive_id(link.get('id') if isinstance(link,dict) else link)
            tx=get('transaction/'+str(ident))['data']
            commercial=bool(isinstance(tx.get('reference'),str) and COMMERCIAL_REF.fullmatch(tx['reference']))
            snapshot=normalize_provider(row.kind,int(row.provider_id),data,tx,commercial=commercial)
            if commercial:
                from accounts.campaign_checkout_r66 import verified_reference
                receipt=verified_reference(snapshot['reference'])
                if not receipt or receipt.payload['provider_id']!=ident or receipt.payload['gross_kobo']!=snapshot['gross_kobo']:raise ValueError('Commercial receipt mismatch')
                snapshot['commercial_campaign']=receipt.payload['campaign']
            elif not SubscriptionPayment.objects.filter(external_reference=snapshot['reference'],verified=True,verified_at__isnull=False,amount_ngn__gt=0).filter(amount_ngn=snapshot['gross_kobo']//100).exists() or snapshot['gross_kobo']%100:raise ValueError('Local payment mismatch')
            status='review' if snapshot['final_review'] else 'observed';due=timezone.now()+timedelta(hours=6)
            # Terminal non-final states still require explicit review, never automatic posting.
            if snapshot['status'] in {'failed','resolved','archived','processed'}:status='review'
            if ProviderCase055l.objects.filter(pk=row.pk,event_digest=row.event_digest).exclude(status='recorded').update(snapshot=snapshot,status=status,next_due=due,attempts=0,updated_at=timezone.now()):result['review' if status=='review' else 'verified']+=1
        except Exception:
            n=min(row.attempts+1,20)
            ProviderCase055l.objects.filter(pk=row.pk,event_digest=row.event_digest).exclude(status='recorded').update(status='manual' if n>=8 else 'retry',attempts=n,next_due=timezone.now()+timedelta(minutes=min(360,2**n)),updated_at=timezone.now());result['retry']+=1
    return result


@transaction.atomic
def confirm_case(*,actor,case_id,evidence,posting_at=None,posting_reason=''):
    from datetime import datetime
    from accounts.models import SubscriptionPayment
    from .models import PaymentReversal055k
    from .finance055k import record_reversal
    if not actor.is_active or not actor.is_superuser:raise PermissionError('Owner required')
    from accounts.models import CampusBusinessSettings
    CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
    row=ProviderCase055l.objects.select_for_update().get(pk=case_id)
    reference=f'paystack:{row.kind}:{row.provider_id}'
    if row.status=='recorded':
        old=PaymentReversal055k.objects.filter(reference=reference).first()
        if not old or old.evidence_sha256!=evidence:raise ValueError('Recorded case evidence differs')
        return old
    if row.kind not in {'refund','dispute'} or row.status!='review' or not row.snapshot.get('final_review') or row.updated_at<timezone.now()-timedelta(hours=24):raise ValueError('Fresh independently verified final case required')
    snapshot=row.snapshot
    if snapshot.get('commercial_campaign'):raise ValueError('Commercial case requires separate bank-backed campaign reconciliation')
    payment=SubscriptionPayment.objects.select_for_update().filter(external_reference=snapshot['reference'],verified=True,verified_at__isnull=False).first()
    if not payment or payment.amount_ngn*100!=snapshot['gross_kobo']:raise ValueError('Payment mismatch')
    # Unidentified previous owner-entered reversals may represent this same refund;
    # route them to manual reconciliation instead of guessing.
    if PaymentReversal055k.objects.filter(payment=payment).exclude(reference__startswith='paystack:').exists():raise ValueError('Historical reversal attribution requires review')
    record=record_reversal(actor=actor,payment_reference=payment.external_reference,reference=reference,kind='refund' if row.kind=='refund' else 'chargeback',amount=snapshot['amount_kobo'],occurred_at=datetime.fromisoformat(snapshot['occurred_at']),evidence=evidence,posting_at=posting_at,posting_reason=posting_reason)
    row.status='recorded';row.save(update_fields=['status','updated_at']);return record
