"""Exact Google order tax/refund facts; never infer merchant tax obligations.
Google's customer total includes tax, and developer revenue is net of tax, fees
and refunds. Missing tax is unknown, not evidence of zero tax. The sanitized
record is kept independently of the legacy integer tax column.
"""
from .google_order_rules_m01 import money


def tax_breakdown(data, parsed):
    line=data['lineItems'][0]
    gross=parsed['amount_kobo']
    if 'total' in line and money(line['total'])!=gross:
        raise ValueError('Google line total differs from single-line order total')
    taxes=[money(obj['tax']) for obj in (data,line) if 'tax' in obj]
    if taxes and (len(set(taxes))!=1 or taxes[0]>gross):
        raise ValueError('Google order and line tax conflict')
    tax=taxes[0] if taxes else None
    history=data.get('orderHistory',{})
    partial_tax=0; partial_amount=0; complete=True
    for event in history.get('partialRefundEvents',[]):
        if event['state']!='PROCESSED_SUCCESSFULLY':continue
        details=event['refundDetails'];partial_amount+=money(details['total'])
        if 'tax' not in details:complete=False
        else:partial_tax+=money(details['tax'])
    final=history.get('refundEvent')
    refund_tax=partial_tax if complete else None
    if final:
        details=final['refundDetails']; amount=money(details['total'])
        final_tax=money(details['tax']) if 'tax' in details else None
        if amount==gross:
            if final_tax is not None and partial_tax>final_tax:raise ValueError('Google final refund tax is below earlier tax refunds')
            refund_tax=final_tax
        elif partial_amount+amount==gross:
            refund_tax=partial_tax+final_tax if complete and final_tax is not None else None
        else:raise ValueError('Google refund tax lacks exact refund principal')
    if tax is not None and partial_tax>tax:raise ValueError('Google partial refund tax exceeds original tax')
    if refund_tax is not None and (refund_tax>parsed['refund_kobo'] or tax is not None and refund_tax>tax):
        raise ValueError('Google refund tax exceeds original tax or principal')
    if tax is not None and final and refund_tax is not None and refund_tax!=tax:
        raise ValueError('Google full refund tax does not reconcile to original tax')
    if tax is not None and refund_tax is not None and parsed['refund_kobo']-refund_tax>gross-tax:
        raise ValueError('Google non-tax refund exceeds original non-tax charge')
    order_details=data.get('orderDetails',{})
    if not isinstance(order_details,dict):raise ValueError('Invalid Google order details')
    inclusive=order_details.get('taxInclusive')
    if inclusive is not None and type(inclusive) is not bool:raise ValueError('Invalid Google tax inclusion indicator')
    return {'customer_total_kobo':gross,'customer_tax_kobo':tax,'customer_refund_kobo':parsed['refund_kobo'],
            'customer_refund_tax_kobo':refund_tax,'developer_net_kobo':parsed['developer_net_kobo'],
            'listing_price_tax_inclusive':inclusive,'listing_price_kobo':money(line['listingPrice']) if 'listingPrice' in line else None}


KIND='finance.google_order_tax_evidence_r45'


def record_tax_evidence(order, breakdown):
    from cwic.models import DomainEvent
    from cwic.services import record_event
    from .policy_runtime_m09 import digest
    # Bind to exact provider order snapshot; do not persist raw token or address.
    if (breakdown['customer_total_kobo']!=order.amount_kobo or breakdown['customer_refund_kobo']!=order.refund_kobo or
            breakdown['developer_net_kobo']!=order.developer_net_kobo or breakdown['customer_tax_kobo'] not in (None,order.tax_kobo)):
        raise ValueError('Google tax evidence differs from order snapshot')
    payload={'order':order.pk,'order_id':order.order_id,'event_at':order.event_at.isoformat(),'state':order.state,**breakdown}
    old=DomainEvent.objects.filter(kind=KIND,payload__order=order.pk,payload__event_at=payload['event_at']).first()
    if old is not None and old.payload!=payload:raise ValueError('Conflicting Google tax evidence at same event time')
    return record_event(key='google-tax-evidence:'+digest(payload),kind=KIND,payload=payload)


def explicit_zero_tax(order, *, refund=False):
    """New snapshots with missing tax fields cannot qualify as zero tax.
    Existing legacy rows remain compatible until their next provider refresh.
    """
    from cwic.models import DomainEvent
    if order.tax_kobo:return False
    records=DomainEvent.objects.filter(kind=KIND,payload__order=order.pk)
    if not records.exists():return True
    event=records.filter(payload__event_at=order.event_at.isoformat(),payload__state=order.state).first()
    if event is None:return False
    value=event.payload
    return (value.get('order_id')==order.order_id and value.get('customer_total_kobo')==order.amount_kobo and
            value.get('customer_refund_kobo')==order.refund_kobo and value.get('developer_net_kobo')==order.developer_net_kobo and
            value.get('customer_tax_kobo')==0 and (not refund or value.get('customer_refund_tax_kobo')==0))
