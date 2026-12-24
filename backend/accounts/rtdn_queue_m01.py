"""Durable environment-isolated RTDN processing for known account-bound receipts."""
from collections import Counter
import uuid
from django.conf import settings
from django.db import transaction
from django.db.models import Q,F
from django.utils import timezone
from .models import GoogleNotificationM01, UnmatchedGoogleNotificationM01
from .rtdn_queue_rules_m01 import event_key,seal,unseal,MAX_ATTEMPTS,LEASE,retry_delay
from .google_billing_m01 import verify_purchase,GoogleUnavailable


def configured():
    from .google_live_m01 import configured as live_configured
    sandbox=bool(settings.DEBUG and getattr(settings,'CW_GOOGLE_RTDN_SANDBOX',False) and getattr(settings,'CW_GOOGLE_BILLING_SANDBOX',False))
    live=bool(live_configured() and getattr(settings,'CW_GOOGLE_RTDN_LIVE',False))
    return bool((sandbox or live) and getattr(settings,'CW_GOOGLE_RTDN_ENCRYPTION_KEY',''))


def enqueue(message,receipt):
    if not configured() or receipt.sandbox!=settings.DEBUG or receipt.provider!='google' or receipt.reference!=message['digest']:
        raise ValueError('Matching provider environment required')
    key=event_key(settings.CW_GOOGLE_RTDN_SUBSCRIPTION,message['message_id'])
    from .unmatched_google_rules_m01 import matching_identity
    prior=UnmatchedGoogleNotificationM01.objects.filter(event_key=key).first()
    if prior:matching_identity(prior,digest=message['digest'],sandbox=settings.DEBUG,kind=message['kind'])
    cipher=seal(settings.CW_GOOGLE_RTDN_ENCRYPTION_KEY,message['token'])
    row,_=GoogleNotificationM01.objects.get_or_create(event_key=key,defaults={'receipt':receipt,'ciphertext':cipher,'kind':message['kind'],'due_at':timezone.now()})
    if row.receipt_id!=receipt.pk or row.kind!=message['kind']:raise ValueError('Notification identity conflict')
    return row


def due(now):
    return Q(state='pending',due_at__lte=now)|Q(state='running',lease_until__lte=now)


def process(limit=10):
    if type(limit) is not int or not 1<=limit<=30 or not configured():raise ValueError('Notification worker unavailable')
    counts=Counter();now=timezone.now()
    scope=GoogleNotificationM01.objects.filter(receipt__sandbox=settings.DEBUG)
    scope.filter(due(now),attempts__gte=MAX_ATTEMPTS).update(state='review',lease_id='',lease_until=None,updated_at=now)
    ids=list(scope.filter(due(now),attempts__lt=MAX_ATTEMPTS).order_by('due_at','pk').values_list('pk',flat=True)[:limit])
    for pk in ids:
        lease=uuid.uuid4().hex;now=timezone.now()
        if not scope.filter(pk=pk).filter(due(now),attempts__lt=MAX_ATTEMPTS).update(state='running',lease_id=lease,lease_until=now+LEASE,attempts=F('attempts')+1,updated_at=now):continue
        row=GoogleNotificationM01.objects.select_related('receipt__user').get(pk=pk)
        state='done';delay=now
        try:
            if row.receipt.sandbox!=settings.DEBUG or row.receipt.provider!='google':raise ValueError('Matching provider environment required')
            token=unseal(settings.CW_GOOGLE_RTDN_ENCRYPTION_KEY,row.ciphertext,row.receipt.reference)
            if row.receipt.sandbox:
                verify_purchase(row.receipt.user,token)
            else:
                from .google_live_m01 import verify_live
                verify_live(row.receipt.user,token,reconcile_existing=True)
        except GoogleUnavailable:
            state='review' if row.attempts>=MAX_ATTEMPTS else 'pending';delay=timezone.now()+retry_delay(row.attempts)
        except (ValueError,KeyError,TypeError):state='review'
        changes=dict(state=state,due_at=delay,lease_id='',lease_until=None,updated_at=timezone.now())
        if state=='done':changes['ciphertext']=''
        if GoogleNotificationM01.objects.filter(pk=pk,lease_id=lease,state='running').update(**changes):counts[state]+=1
    return dict(counts)
