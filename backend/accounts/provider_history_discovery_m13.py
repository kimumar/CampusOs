"""Read-only discovery of missing Paystack subscription invoice signals.

Only an exact provider-confirmed transaction + invoice + subscription identity is
queued for the existing M01 verification worker. Everything else is a sanitized
review observation; this scanner never creates a payment, entitlement, reward or
withdrawal and never stores customer PII or authorization data.
"""
import hashlib,json
from urllib.parse import urlencode,quote
from django.conf import settings
from django.db import transaction,IntegrityError
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from .models import (CommerceRenewalM01,ProviderHistoryScanM13,ProviderHistoryObservationM13,
                     PaystackRenewalInvoiceM01,SubscriptionPayment)
from .paystack_service import management_call,PaystackUnavailable
from .paystack_live_rules_m01 import subscription_identity
from .provider_history_rules_m13 import transaction_candidate,exact_subscription_invoice,matching_transaction_identity
from .commerce_rules_m01 import code as safe_code
from .business_m09 import audit


def _hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),default=str).encode()).hexdigest()


def _safe_reference(value):
    if not isinstance(value,str) or not 4<=len(value)<=120:raise ValueError('Invalid provider transaction reference')
    return value


def _observation(renewal,detail,customer_code,plan_code,state,reason,invoice_code=''):
    reference=_safe_reference(detail.get('reference'))
    amount=detail.get('amount') if type(detail.get('amount')) is int and detail.get('amount')>=0 else 0
    paid=parse_datetime(detail.get('paid_at','')) if isinstance(detail.get('paid_at'),str) else None
    sanitized={'reference':reference,'amount':amount,'status':detail.get('status'),'domain':detail.get('domain'),
               'paid_at':detail.get('paid_at'),'invoice_present':bool(invoice_code),'subscription_present':bool(detail.get('subscription_code') or detail.get('subscription'))}
    defaults={'renewal':renewal,'amount_kobo':amount,'provider_paid_at':paid,
              'customer_sha256':_hash(customer_code),'plan_sha256':_hash(plan_code),
              'snapshot_sha256':_hash(sanitized),'invoice_sha256':_hash(invoice_code) if invoice_code else '',
              'state':state,'reason':reason[:120]}
    row,created=ProviderHistoryObservationM13.objects.get_or_create(provider='paystack',external_reference=reference,defaults=defaults)
    if not created and row.renewal_id!=renewal.pk:
        # Never reassign a provider transaction observation between subscriber agreements.
        audit('paystack_history_reference_collision',{'observation':row.pk,'existing_renewal':row.renewal_id,'candidate_renewal':renewal.pk})
        return row,False
    if not created:
        for key,value in defaults.items():setattr(row,key,value)
        row.save(update_fields=list(defaults))
    return row,created


def scan_one(renewal_id,pages_per_run=3):
    if settings.DEBUG or not getattr(settings,'CW_M13_PROVIDER_HISTORY_DISCOVERY_ENABLED',False):
        raise ValueError('Provider history discovery is disabled in this environment')
    if type(pages_per_run) is not int or not 1<=pages_per_run<=5:raise ValueError('Invalid bounded page count')
    renewal=CommerceRenewalM01.objects.select_related('user','receipt').get(pk=renewal_id,receipt__sandbox=False,receipt__provider='paystack',provider_code__gt='')
    subscription=management_call('GET','/subscription/'+quote(renewal.provider_code,safe=''))
    from .paystack_live_m01 import verify_renewal_subscription_snapshot,agreement_plan
    identity=verify_renewal_subscription_snapshot(renewal,subscription)
    plan_code=agreement_plan(renewal)
    if not renewal.plan_amount_verified:raise ValueError('Verified renewal price snapshot required')
    customer_code=identity
    customer=subscription.get('customer') if isinstance(subscription.get('customer'),dict) else {}
    customer_id=customer.get('id')
    if type(customer_id) is not int or customer_id<=0 or customer.get('customer_code')!=customer_code:
        raise ValueError('Paystack customer identity is incomplete')
    cursor,_=ProviderHistoryScanM13.objects.get_or_create(renewal=renewal)
    counts={'pages':0,'candidates':0,'imported':0,'review':0,'already_local':0}
    for _ in range(pages_per_run):
        with transaction.atomic():
            cursor=ProviderHistoryScanM13.objects.select_for_update().get(pk=cursor.pk)
            page=cursor.next_page
        query=urlencode({'customer':customer_id,'status':'success','perPage':100,'page':page,'from':renewal.receipt.expires_at.isoformat()})
        payload=management_call('GET','/transaction?'+query,listing=True)
        rows=payload[0] if isinstance(payload,tuple) and len(payload)==2 else None
        if not isinstance(rows,list) or len(rows)>100:raise ValueError('Unexpected Paystack transaction history response')
        counts['pages']+=1
        for item in rows:
            if not matching_transaction_identity(item,customer_code=customer_code,plan_code=plan_code):continue
            if not transaction_candidate(item,customer_code=customer_code,plan_code=plan_code,amount_kobo=renewal.plan_amount_kobo):
                _observation(renewal,item,customer_code,plan_code,'review','historical_amount_or_currency_mismatch')
                counts['review']+=1;continue
            counts['candidates']+=1
            reference=_safe_reference(item['reference'])
            local_invoice=PaystackRenewalInvoiceM01.objects.filter(transaction_reference=reference).first()
            local_payment=SubscriptionPayment.objects.filter(external_reference=reference).first()
            if local_invoice or local_payment:
                if (local_invoice and local_invoice.renewal_id!=renewal.pk) or (local_payment and (local_payment.user_id!=renewal.user_id or local_payment.amount_ngn*100!=renewal.plan_amount_kobo)):
                    _observation(renewal,item,customer_code,plan_code,'review','local_reference_identity_conflict')
                    counts['review']+=1
                else:
                    if local_payment and local_payment.verified and local_payment.verified_at and local_payment.plan=='monthly' and local_payment.service_starts_at and local_payment.service_ends_at:
                        _observation(renewal,item,customer_code,plan_code,'ignored','verified_local_payment_present')
                    else:
                        _observation(renewal,item,customer_code,plan_code,'imported','local_invoice_pending_verification')
                    counts['already_local']+=1
                continue
            transaction_id=item.get('id')
            if type(transaction_id) is not int or transaction_id<=0:
                _observation(renewal,item,customer_code,plan_code,'review','transaction_id_missing')
                counts['review']+=1;continue
            detail=management_call('GET','/transaction/'+str(transaction_id))
            exact=exact_subscription_invoice(detail,subscription_code=renewal.provider_code,reference=reference,amount_kobo=renewal.plan_amount_kobo,customer_code=customer_code,plan_code=plan_code)
            if not exact:
                invoice=detail.get('invoice_code') if isinstance(detail,dict) else ''
                _observation(renewal,detail if isinstance(detail,dict) else item,customer_code,plan_code,'review','invoice_or_subscription_identity_not_exact',invoice if isinstance(invoice,str) else '')
                counts['review']+=1;continue
            paid_at=parse_datetime(exact['paid_at'])
            if paid_at is None or paid_at<renewal.receipt.expires_at:
                _observation(renewal,detail,customer_code,plan_code,'review','payment_outside_renewal_window',exact['invoice_code'])
                counts['review']+=1;continue
            try:
                invoice,_=PaystackRenewalInvoiceM01.objects.get_or_create(invoice_code=exact['invoice_code'],
                    defaults={'transaction_reference':reference,'renewal':renewal,'provider_paid_at':paid_at,'state':'pending','due_at':timezone.now()})
                if invoice.transaction_reference!=reference or invoice.renewal_id!=renewal.pk:
                    _observation(renewal,detail,customer_code,plan_code,'review','invoice_identity_conflict',exact['invoice_code'])
                    counts['review']+=1;continue
                _observation(renewal,detail,customer_code,plan_code,'imported','exact_invoice_queued',exact['invoice_code'])
                counts['imported']+=1
            except IntegrityError:
                _observation(renewal,detail,customer_code,plan_code,'review','invoice_unique_conflict',exact['invoice_code'])
                counts['review']+=1
        with transaction.atomic():
            cursor=ProviderHistoryScanM13.objects.select_for_update().get(pk=cursor.pk)
            if cursor.next_page!=page:
                # Another bounded scan advanced this cursor; do not overwrite newer progress.
                break
            cursor.last_scanned_at=timezone.now();cursor.last_error=''
            cursor.next_page=1 if len(rows)<100 else page+1
            cursor.state='complete' if len(rows)<100 else 'active'
            cursor.save(update_fields=['last_scanned_at','last_error','next_page','state','updated_at'])
        if len(rows)<100:break
    audit('paystack_provider_history_scan',{'renewal':renewal.pk,**counts,'money_moved':False})
    return counts


def scan_active(limit=20,pages_per_run=2):
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('Invalid bounded renewal scan')
    ids=list(CommerceRenewalM01.objects.filter(receipt__sandbox=False,receipt__provider='paystack',provider_code__gt='',state__in=('active','cancelled','review')).order_by('history_scan__last_scanned_at','pk').values_list('pk',flat=True)[:limit])
    results=[]
    for renewal_id in ids:
        try:results.append({'renewal_id':renewal_id,**scan_one(renewal_id,pages_per_run)})
        except PaystackUnavailable:
            # Record failed attempts too so one unavailable account cannot starve all later scans.
            ProviderHistoryScanM13.objects.update_or_create(renewal_id=renewal_id,defaults={'state':'review','last_error':'PaystackUnavailable','last_scanned_at':timezone.now()})
            results.append({'renewal_id':renewal_id,'state':'provider_unavailable'})
        except (ValueError,TypeError,KeyError) as exc:
            ProviderHistoryScanM13.objects.update_or_create(renewal_id=renewal_id,defaults={'state':'review','last_error':type(exc).__name__[:100],'last_scanned_at':timezone.now()})
            results.append({'renewal_id':renewal_id,'state':'review','error_class':type(exc).__name__})
    return {'renewals_scanned':len(results),'results':results,'payments_created':0,'rewards_posted':0,'money_moved':False}
