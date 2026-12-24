"""Owner-reviewed attachment ingestion; no retyping of itemised amounts."""
from django.db import transaction
from cwic.models import FinanceAttachment,DomainEvent
from cwic.finance055k import source_evidence
from cwic.services import record_event
from .google_earnings_csv_r47 import parse,cumulative
from .google_itemised_settlement_r46 import allocate,history,BATCH,_lock
from .models import GoogleOrderM01
from .business_m09 import owner
from .policy_runtime_m09 import digest


@transaction.atomic
def ingest(actor,reference,at,statement_id,evidence):
    owner(actor);_lock();source_evidence(evidence)
    raw=bytes(FinanceAttachment.objects.get(sha256=evidence).content)
    rows=parse(raw)
    key='google-earnings-import:'+evidence
    prior=DomainEvent.objects.filter(key=key).first()
    if prior:
        if prior.kind!='finance.google_earnings_import_r47' or prior.payload['reference']!=reference:raise ValueError('Report already consumed by another payout')
        batch=DomainEvent.objects.get(pk=prior.payload['batch'],kind=BATCH)
        return allocate(actor,reference,at,statement_id,evidence,batch.payload['submitted'])
    if DomainEvent.objects.filter(kind=BATCH,payload__evidence=evidence).exists():raise ValueError('Report already used by an itemised payout')
    orders={o.order_id:o for o in GoogleOrderM01.objects.select_for_update().filter(order_id__in=rows)}
    if set(orders)!=set(rows):
        # No ownership inference from a GPA number. Preserve entire report for review.
        raise ValueError('Report contains unbound orders; resolve ownership before posting')
    items=[]
    for oid,delta in sorted(rows.items()):
        order=orders[oid];previous,_,_,_=history(order)
        items.append({'order':order.pk,'snapshot':cumulative(previous,delta)})
    batch=allocate(actor,reference,at,statement_id,evidence,items)
    record_event(key=key,kind='finance.google_earnings_import_r47',payload={'reference':reference,'batch':batch.pk,'evidence':evidence,'orders':sorted(rows)})
    return batch
