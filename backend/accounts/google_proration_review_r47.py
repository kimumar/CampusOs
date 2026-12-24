"""Owner-reviewed, provider-priced non-overlapping funded proration interval.
Does not change access or authorize a new base plan. Overlapping funded intervals
must be separately reconciled before posting, never double recognized.
"""
import re
from urllib.parse import quote
from django.db import transaction
from django.utils import timezone
from cwic.models import FinanceAttachment,DomainEvent
from cwic.services import record_event
from cwic.finance055k import source_evidence
from .business_m09 import owner
from .google_live_m01 import configured
from .google_billing_m01 import publisher
from .google_order_rules_m01 import observe_order
from .google_earnings_csv_r47 import parse,cumulative
from .google_tax_evidence_r45 import tax_breakdown,record_tax_evidence
from .google_price_evidence_r34 import order_identity,record_price_authorization
from .google_itemised_settlement_r46 import _lock,_gate
from .models import GooglePurchaseM01,GoogleOrderM01,SubscriptionPayment,StudentUser
from .policy_runtime_m09 import digest

KIND='finance.google_proration_review_r47'


def reviewed(order):
    return DomainEvent.objects.filter(key=f'google-proration-review:{order.pk}',kind=KIND).first()


def authorized(order,price_event):
    proof=reviewed(order)
    if not proof:return False
    p=proof.payload
    try:
        source_evidence(p['evidence'])
        return (all(p.get(k)==v for k,v in order_identity(order).items()) and p['account']==str(order.purchase.receipt.user_id) and digest(p)==price_event['readback_sha256'] and not order.intro and p['access_changed'] is False)
    except (ValueError,KeyError,TypeError):return False


def is_phase(raw):
    try:
        phase=raw['lineItems'][0]['subscriptionDetails']['offerPhaseDetails']
        return isinstance(phase,dict) and set(phase)=={'prorationPeriodDetails'} and isinstance(phase['prorationPeriodDetails'],dict)
    except (KeyError,IndexError,TypeError):return False


@transaction.atomic
def review(actor,purchase_id,oid,evidence,note):
    owner(actor);_gate();_lock()
    if not configured() or not re.fullmatch(r'GPA\.[A-Za-z0-9.\-]{1,100}',oid) or not 10<=len(note.strip())<=240:raise ValueError('Exact owner review required')
    source_evidence(evidence)
    purchase=GooglePurchaseM01.objects.select_for_update().select_related('receipt').get(pk=purchase_id,receipt__provider='google',receipt__sandbox=False)
    StudentUser.objects.select_for_update().get(pk=purchase.receipt.user_id)
    raw=publisher('GET','/orders/'+quote(oid,safe=''))
    if not is_phase(raw):raise ValueError('Provider proration phase required')
    values=observe_order(raw,order_id=oid,digest=purchase.receipt.reference,allow_proration=True)
    now=timezone.now()
    if values['event_at']>now or values['state'] not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED'):raise ValueError('Final paid provider proration required')
    amounts=cumulative(None,parse(bytes(FinanceAttachment.objects.get(sha256=evidence).content))[oid])
    tax=tax_breakdown(raw,values)
    if (amounts['gross_kobo'],amounts['tax_kobo'],amounts['refund_kobo'],amounts['refund_tax_kobo'],amounts['net_kobo'])!=(values['amount_kobo'],tax['customer_tax_kobo'],values['refund_kobo'],tax['customer_refund_tax_kobo'],values['developer_net_kobo']):raise ValueError('Report and provider proration amounts differ')
    others=GoogleOrderM01.objects.filter(purchase__receipt__user_id=purchase.receipt.user_id,purchase__receipt__sandbox=False).exclude(order_id=oid)
    if not others.filter(service_end__lte=values['service_start'],state__in=('PROCESSED','PARTIALLY_REFUNDED','REFUNDED')).exists():raise ValueError('Verified prior funded period required')
    if others.filter(service_start__lt=values['service_end'],service_end__gt=values['service_start']).exists() or SubscriptionPayment.objects.filter(user_id=purchase.receipt.user_id,verified=True,service_starts_at__lt=values['service_end'],service_ends_at__gt=values['service_start']).exists():raise ValueError('Overlapping plan-change service requires reviewed allocation')
    order,created=GoogleOrderM01.objects.get_or_create(order_id=oid,defaults={'purchase':purchase,'reconciled_at':now,**values})
    if order.purchase_id!=purchase.pk or any(getattr(order,k)!=values[k] for k in ('amount_kobo','intro','service_start','service_end')):raise ValueError('Proration identity conflict')
    if not created:
        proof=reviewed(order)
        if not proof or proof.payload['evidence']!=evidence:raise ValueError('Existing order requires original proration review')
        return order
    record_tax_evidence(order,tax)
    payload={**order_identity(order),'account':str(purchase.receipt.user_id),'evidence':evidence,'actor':str(actor.pk),'note':note.strip(),'access_changed':False}
    record_event(key=f'google-proration-review:{order.pk}',kind=KIND,payload=payload)
    record_price_authorization(order,'proration_review',readback_sha256=digest(payload))
    return order
