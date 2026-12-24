"""Durable inventory of Google order IDs from an owner-reviewed provider report.
Provider GETs recover existing bound receipts and terminal historical orders
with an original exact checkout quote. No token is accepted from the operator.
"""
from urllib.parse import quote
from django.db import transaction
from django.db.models import Exists,OuterRef,Value,CharField
from django.db.models.functions import Concat,Cast
from django.utils import timezone
from cwic.services import record_event
from cwic.models import DomainEvent
from .models import CommerceRecoveryCaseM01,CommerceScanCursorM01,GooglePurchaseM01
from .commerce_recovery_cases_m01 import observe
from .commerce_rules_m01 import token_digest
from .financial_evidence_rules_r37 import order_identifiers
from .google_billing_m01 import publisher,GoogleUnavailable
from .google_live_m01 import configured
from .google_history_m01 import recover_order

KIND='historical_order_inventory'


@transaction.atomic
def enqueue(actor,raw):
    from .business_m09 import owner
    owner(actor)
    if not configured():raise ValueError('Live provider history unavailable')
    ids=order_identifiers(raw)
    for oid in ids:
        row=observe('google',KIND,oid,reference=oid)
        if not DomainEvent.objects.filter(key=f'm13-google-inventory-verified:{row.pk}').exists():
            CommerceRecoveryCaseM01.objects.filter(pk=row.pk).update(state='open')
    return {'queued':len(ids),'money_moved':False,'provider_history_complete':False}


def scan_inventory(limit=10):
    if not configured() or type(limit) is not int or not 1<=limit<=30:raise ValueError('Historical inventory unavailable')
    from .worker_run056y import checkpoint
    cursor,_=CommerceScanCursorM01.objects.get_or_create(name='m13-google-inventory')
    last=cursor.window_start
    q=CommerceRecoveryCaseM01.objects.filter(provider='google',kind=KIND,pk__gt=last).annotate(done_key=Concat(Value('m13-google-inventory-verified:'),Cast('pk',output_field=CharField())))
    rows=list(q.filter(~Exists(DomainEvent.objects.filter(key=OuterRef('done_key'),kind='finance.google_historical_order_recovered_r37'))).order_by('pk')[:limit])
    counts={'verified':0,'historical_bound':0,'unbound':0,'review':0,'unavailable':0,'money_moved':False}
    for row in rows:
        checkpoint()
        try:
            oid=order_identifiers(row.reference)[0]
            data=publisher('GET','/orders/'+quote(oid,safe=''))
            if data.get('orderId')!=oid:raise ValueError('Order identity conflict')
            digest=token_digest(data.get('purchaseToken'))
            purchase=GooglePurchaseM01.objects.filter(receipt__provider='google',receipt__sandbox=False,receipt__reference=digest).first()
            if not purchase:
                from .google_history_binding_r43 import recover_terminal_unbound
                try:purchase=recover_terminal_unbound(oid,data)
                except (ValueError,TypeError,KeyError):
                    from .google_history_discovery_r47 import recover_from_staged
                    try:purchase=recover_from_staged(oid,data)
                    except (ValueError,TypeError,KeyError,PermissionError):
                        counts['unbound']+=1;continue
                counts['historical_bound']+=1
            else:
                # Independently re-fetch inside the established verified history path.
                recover_order(purchase.pk,oid)
            with transaction.atomic():
                locked=CommerceRecoveryCaseM01.objects.select_for_update().get(pk=row.pk)
                if not DomainEvent.objects.filter(key=f'm13-google-inventory-verified:{row.pk}').exists():
                    record_event(key=f'm13-google-inventory-verified:{row.pk}',kind='finance.google_historical_order_recovered_r37',payload={'case':row.pk,'purchase':purchase.pk,'order_id':oid})
                    locked.state='reviewed';locked.save(update_fields=['state','updated_at'])
            counts['verified']+=1
        except GoogleUnavailable:counts['unavailable']+=1
        except (ValueError,TypeError,KeyError):counts['review']+=1
    new=rows[-1].pk if len(rows)==limit else 0
    if not CommerceScanCursorM01.objects.filter(pk=cursor.pk,window_start=last).update(window_start=new,updated_at=timezone.now()):raise ValueError('Inventory cursor changed')
    return counts
