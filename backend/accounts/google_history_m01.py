"""Read-only provider history recovery; records order evidence, never moves money."""
from collections import Counter
from datetime import timedelta
from urllib.parse import quote,urlencode
from django.db import transaction
from django.db.models import F,Q,Exists,OuterRef
from django.utils import timezone
from .models import GooglePurchaseM01,GoogleOrderM01,CommerceReceiptM01,GooglePurchaseReservationM01
from .commerce_rules_m01 import token_digest
from .google_order_rules_m01 import observe_order, assert_frozen_price
from .google_live_m01 import configured,project
from .google_billing_m01 import publisher,GoogleUnavailable


def recover_order(purchase_id,order_id):
    if not configured():raise ValueError('Live order recovery disabled')
    import re
    if not isinstance(order_id,str) or not re.fullmatch(r'GPA\.[A-Za-z0-9.\-]{1,100}',order_id):raise ValueError('Invalid order identity')
    purchase=GooglePurchaseM01.objects.select_related('receipt__user').get(pk=purchase_id,receipt__sandbox=False,receipt__provider='google')
    raw_order=publisher('GET','/orders/'+quote(order_id,safe=''))
    from .google_promotion_r45 import quote_for,funded_for
    reservation=GooglePurchaseReservationM01.objects.filter(user_id=purchase.receipt.user_id,purchase_digest=purchase.receipt.reference).order_by('-pk').first()
    promotion=quote_for(reservation);discounted=False
    if promotion:
        from .google_order_rules_m01 import observe_promotion_order
        evidence,discounted=observe_promotion_order(raw_order,order_id=order_id,digest=purchase.receipt.reference,quote=promotion.payload)
    else:
        from .google_proration_review_r47 import reviewed,is_phase
        known=GoogleOrderM01.objects.filter(order_id=order_id,purchase=purchase).first()
        if known and reviewed(known) and not is_phase(raw_order):raise ValueError('Reviewed proration phase changed')
        evidence=observe_order(raw_order,order_id=order_id,digest=purchase.receipt.reference,allow_proration=bool(known and reviewed(known)))
    from .google_tax_evidence_r45 import tax_breakdown,record_tax_evidence
    order_tax=tax_breakdown(raw_order,evidence)
    if evidence['state'] not in ('PROCESSED','PARTIALLY_REFUNDED','REFUNDED','PENDING_REFUND'):raise ValueError('No verified funded order')
    with transaction.atomic():
        from .models import CampusBusinessSettings
        CampusBusinessSettings.current();CampusBusinessSettings.objects.select_for_update().get(pk=1)
        user=type(purchase.receipt.user).objects.select_for_update().get(pk=purchase.receipt.user_id)
        purchase=GooglePurchaseM01.objects.select_for_update().get(pk=purchase_id)
        recorded=GoogleOrderM01.objects.filter(order_id=order_id,purchase=purchase).first()
        frozen=GooglePurchaseReservationM01.objects.filter(user=user,purchase_digest=purchase.receipt.reference).order_by('-pk').first()
        if promotion and (quote_for(frozen) is None or quote_for(frozen).pk!=promotion.pk):raise ValueError('Historical promotion binding changed')
        if discounted and (recorded is None or funded_for(recorded) is None or funded_for(recorded).pk!=promotion.pk):raise ValueError('Historical promotion lacks original funded order')
        assert_frozen_price(evidence,recorded=recorded,quote=frozen)
        from .google_lifecycle_rules_r44 import historical_period
        others=GoogleOrderM01.objects.filter(purchase__receipt__user_id=user.pk,purchase__receipt__sandbox=False).exclude(order_id=order_id)
        from .models import SubscriptionPayment
        pay=SubscriptionPayment.objects.filter(user=user,verified=True,plan='monthly')
        overlaps_pay=pay.filter(service_starts_at__lt=evidence['service_end'],service_ends_at__gt=evidence['service_start']).exists()
        historical_period(evidence,existing=bool(recorded),quote_created=frozen.created_at if frozen else None,
            overlapping=overlaps_pay or others.filter(service_start__lt=evidence['service_end'],service_end__gt=evidence['service_start']).exists(),
            intro_exists=others.filter(intro=True).exists())
        row,created=GoogleOrderM01.objects.get_or_create(order_id=order_id,defaults={'purchase':purchase,**evidence})
        if row.purchase_id!=purchase.pk or any(getattr(row,k)!=evidence[k] for k in ('amount_kobo','intro','service_start','service_end')):raise ValueError('Historical order identity conflict')
        if created:
            from .google_price_evidence_r34 import record_price_authorization
            if not frozen:raise ValueError('Historical order lacks verified frozen quote')
            record_price_authorization(row,'frozen_quote',policy_id=frozen.policy_id,reservation_id=frozen.pk,readback_sha256=frozen.provider_readback_sha256)
        if not created:
            from .closure_rules_r40 import assert_order_transition
            assert_order_transition(row,evidence)
        for k in ('tax_kobo','developer_net_kobo','refund_kobo','state','event_at'):setattr(row,k,evidence[k])
        row.reconciled_at=timezone.now();row.save(update_fields=['tax_kobo','developer_net_kobo','refund_kobo','state','event_at','reconciled_at'])
        record_tax_evidence(row,order_tax)
        from .models import GoogleSettlementAllocationM01
        if row.refund_kobo and GoogleSettlementAllocationM01.objects.filter(order=row).exists():
            from .commerce_recovery_cases_m01 import observe
            from .google_refund_evidence_r36 import record_verified_refund
            record_verified_refund(row)
            observe('google','settled_order_refund',row.order_id,reference=row.order_id)
        # A refund of an older order must not revoke a later independently paid
        # period. A full refund of the current order revokes only its own grant.
        if purchase.latest_order==order_id and row.state=='REFUNDED' and not purchase.superseded_by_id:
            from .google_lifecycle_rules_r44 import TERMINAL
            CommerceReceiptM01.objects.filter(pk=purchase.receipt_id).exclude(state__in=TERMINAL).update(state='REFUNDED')
            project(user)
    return row.state


def reconcile_known(limit=10):
    if not configured() or type(limit) is not int or not 1<=limit<=30:raise ValueError('Historical reconciliation unavailable')
    cutoff=timezone.now()-timedelta(days=1);counts=Counter()
    rows=list(GoogleOrderM01.objects.filter(purchase__receipt__sandbox=False).filter(Q(reconciliation_attempt_at__isnull=True)|Q(reconciliation_attempt_at__lte=cutoff)).order_by(F('reconciliation_attempt_at').asc(nulls_first=True),'pk').values_list('pk','purchase_id','order_id')[:limit])
    from .worker_run056y import checkpoint
    for pk,purchase_id,oid in rows:
        checkpoint()
        GoogleOrderM01.objects.filter(pk=pk).update(reconciliation_attempt_at=timezone.now())
        try:recover_order(purchase_id,oid);counts['verified']+=1
        except GoogleUnavailable:counts['unavailable']+=1
        except (ValueError,TypeError,KeyError):counts['review']+=1
    return dict(counts)


def missing_known_orders():
    return GooglePurchaseM01.objects.filter(receipt__sandbox=False,receipt__provider='google').exclude(latest_order='').filter(~Exists(GoogleOrderM01.objects.filter(purchase_id=OuterRef('pk'),order_id=OuterRef('latest_order'))))


def reconcile_missing_known(limit=10):
    """Rotate through known provider identities without inventing orders or charges."""
    if not configured() or type(limit) is not int or not 1<=limit<=30:raise ValueError('Historical reconciliation unavailable')
    from .models import CommerceScanCursorM01
    from .commerce_recovery_cases_m01 import observe
    from .worker_run056y import checkpoint
    cursor,_=CommerceScanCursorM01.objects.get_or_create(name='m13-google-missing-order')
    last=cursor.window_start;counts=Counter()
    rows=list(missing_known_orders().filter(pk__gt=last).order_by('pk').values_list('pk','receipt__reference','latest_order')[:limit])
    for pk,digest,oid in rows:
        checkpoint()
        try:recover_order(pk,oid);counts['verified']+=1
        except GoogleUnavailable:counts['unavailable']+=1
        except (ValueError,TypeError,KeyError):
            observe('google','missing_order_history',digest);counts['review']+=1
    next_id=rows[-1][0] if len(rows)==limit else 0
    if not CommerceScanCursorM01.objects.filter(pk=cursor.pk,window_start=last).update(window_start=next_id,updated_at=timezone.now()):raise ValueError('Concurrent history scan cursor change')
    return dict(counts)


def scan_voids(max_pages=5):
    if not configured() or type(max_pages) is not int or not 1<=max_pages<=20:raise ValueError('Voids scan unavailable')
    from .models import CommerceScanCursorM01
    from .commerce_closure_rules_m01 import next_cursor
    from .commerce_recovery_cases_m01 import observe
    counts=Counter();seen=set()
    now_ms=int(timezone.now().timestamp()*1000)
    with transaction.atomic():
        cursor,_=CommerceScanCursorM01.objects.get_or_create(name='google-voids')
        cursor=CommerceScanCursorM01.objects.select_for_update().get(pk=cursor.pk)
        if not cursor.cursor:
            cursor.window_start=now_ms-29*86400000;cursor.window_end=now_ms
            cursor.save(update_fields=['window_start','window_end','updated_at'])
        page_token=cursor.cursor;window_start=cursor.window_start;window_end=cursor.window_end
    for _ in range(max_pages):
        from .worker_run056y import checkpoint
        checkpoint()
        args={'type':1,'maxResults':50,'startTime':window_start,'endTime':window_end}
        if page_token:args['token']=page_token
        result=publisher('GET','/purchases/voidedpurchases?'+urlencode(args))
        rows=result.get('voidedPurchases',[])
        if not isinstance(rows,list) or len(rows)>50:raise ValueError('Invalid void history')
        for entry in rows:
            checkpoint()
            try:
                if not isinstance(entry,dict) or not entry.get('orderId','').startswith('GPA.'):continue
                digest=token_digest(entry.get('purchaseToken'))
                oid=entry['orderId']
                purchase=GooglePurchaseM01.objects.filter(receipt__reference=digest,receipt__provider='google',receipt__sandbox=False).first()
                if not purchase:
                    observe('google','unmatched_void',digest,reference=oid)
                    # Google's voided-purchases feed supplies an independently
                    # observed order ID; queue it for the existing read-only
                    # ownership/quote verifier instead of requiring manual import.
                    from .google_history_inventory_r37 import KIND
                    observe('google',KIND,oid,reference=oid)
                    counts['unmatched']+=1;continue
                recover_order(purchase.pk,oid);counts['verified']+=1
            except GoogleUnavailable:
                # Do not advance the page past a transient verification failure.
                counts['unavailable']+=1;return {**counts,'complete':False}
            except (ValueError,TypeError,KeyError):
                observe('google','void_review',str(entry.get('orderId','invalid')) if isinstance(entry,dict) else 'invalid');counts['review']+=1
        token=next_cursor((result.get('tokenPagination') or {}).get('nextPageToken'),page_token)
        if token and token in seen:raise ValueError('Repeated pagination')
        if not CommerceScanCursorM01.objects.filter(name='google-voids',cursor=page_token,window_start=window_start,window_end=window_end).update(cursor=token,updated_at=timezone.now()):raise ValueError('Concurrent scan cursor change')
        if not token:return {**counts,'complete':True}
        seen.add(token);page_token=token
    return {**counts,'complete':False}
