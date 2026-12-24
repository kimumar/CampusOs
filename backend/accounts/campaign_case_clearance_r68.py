"""Owner-reviewed, independently read-back no-loss commercial dispute clearance.
A declined dispute by itself is not evidence that the issuer decided for the merchant.
Require exact current provider state plus distinct uploaded final-decision and bank evidence.
"""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from cwic.models import DomainEvent,ProviderCase055l
from cwic.services import record_event
from cwic.finance053 import check
from cwic.finance055k import source_evidence
from cwic.provider_rules055l import normalize_provider,positive_id
from .commercial_collection_m15 import gate,lock,documents
from .campaign_finance_r65 import evidence
from .campaign_checkout_r66 import billing,settlement_data
KIND='finance.commercial_dispute_clearance_r68'


from .campaign_provider_batch_r68 import no_loss


@transaction.atomic
def clear(actor,case_id,decision_digest,bank_digest,attested):
    gate(actor);lock();documents(decision_digest,bank_digest)
    row=ProviderCase055l.objects.select_for_update().get(pk=case_id);p=row.snapshot;identity=p.get('commercial_campaign')
    if not identity or row.kind!='dispute' or row.status!='review' or attested is not True or not getattr(settings,'PAYSTACK_SECRET_KEY','').startswith('sk_live_'):raise ValueError('Reviewed commercial dispute and live provider configuration required')
    _,invoice=billing(identity);v=settlement_data(invoice)
    if not no_loss(p,v['reference'],v['gross_kobo']):raise ValueError('No exact zero-refund resolved dispute evidence')
    key=f'r68-commercial-clear:{row.pk}:{row.event_digest}'
    old=DomainEvent.objects.filter(key=key,kind=KIND).first()
    if old:
        if (old.payload['decision_evidence'],old.payload['bank_evidence'])!=(decision_digest,bank_digest) or not cleared(row):raise ValueError('Conflicting or stale clearance')
        return old
    from .paystack_reconcile035 import get,pages
    data=get('dispute/'+str(positive_id(int(row.provider_id))))['data'];tx=get('transaction/'+str(v['provider_id']))['data']
    fresh=normalize_provider('dispute',int(row.provider_id),data,tx,commercial=True)
    if not no_loss(fresh,v['reference'],v['gross_kobo']) or positive_id(tx.get('id'))!=v['provider_id']:raise ValueError('Current dispute readback does not match zero-refund outcome')
    refunds=list(pages('refund',{'transaction':v['provider_id']},limit=5))
    # Do not clear a case when another nonfailed refund exists or identity cannot be verified.
    for r in refunds:
        link=r.get('transaction');link=link.get('id') if isinstance(link,dict) else link
        if positive_id(link)!=v['provider_id'] or r.get('status')!='failed':raise ValueError('Related refund requires separate reconciliation')
    check(actor,'Reviewed final dispute decision',timezone.now(),decision_digest);check(actor,'Reviewed no-loss bank reconciliation',timezone.now(),bank_digest)
    evidence(decision_digest);evidence(bank_digest)
    return record_event(key=key,kind=KIND,payload={'case':row.pk,'event_digest':row.event_digest,'campaign':identity,'reference':v['reference'],'snapshot':p,'decision_evidence':decision_digest,'bank_evidence':bank_digest,'actor':str(actor.pk)})


def cleared(row):
    if row.kind!='dispute' or row.status!='review':return False
    x=DomainEvent.objects.filter(kind=KIND,key=f'r68-commercial-clear:{row.pk}:{row.event_digest}').first()
    if not x:return False
    p=x.payload;_,invoice=billing(row.snapshot['commercial_campaign']);v=settlement_data(invoice)
    if p['case']!=row.pk or p['event_digest']!=row.event_digest or p['snapshot']!=row.snapshot or p['campaign']!=row.snapshot['commercial_campaign'] or p['reference']!=v['reference'] or not no_loss(row.snapshot,v['reference'],v['gross_kobo']):return False
    documents(p['decision_evidence'],p['bank_evidence']);return True
