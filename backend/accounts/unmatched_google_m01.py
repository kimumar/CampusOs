"""Durable encrypted unmatched pushes; only promote to an existing bound receipt.
No user identity, entitlement, payment or purchase can be created here.
"""
from collections import Counter
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .models import CommerceReceiptM01, GoogleNotificationM01, UnmatchedGoogleNotificationM01
from .rtdn_queue_m01 import configured
from .rtdn_queue_rules_m01 import seal, unseal
from .unmatched_google_rules_m01 import validate_message, matching_identity, waiting_delay, MAX_WAIT


@transaction.atomic
def retain(message):
    if not configured():
        raise ValueError('Notification storage unavailable')
    key, digest = validate_message(message, settings.CW_GOOGLE_RTDN_SUBSCRIPTION)
    existing = GoogleNotificationM01.objects.filter(event_key=key).select_related('receipt').first()
    if existing:
        if existing.receipt.reference != digest or existing.receipt.sandbox is not settings.DEBUG or existing.kind != message['kind']:
            raise ValueError('Notification identity conflict')
        return None
    row, _ = UnmatchedGoogleNotificationM01.objects.get_or_create(event_key=key, defaults={
        'token_digest': digest, 'sandbox': settings.DEBUG, 'kind': message['kind'],
        'ciphertext': seal(settings.CW_GOOGLE_RTDN_ENCRYPTION_KEY, message['token']), 'due_at': timezone.now()})
    matching_identity(row, digest=digest, sandbox=settings.DEBUG, kind=message['kind'])
    return row


@transaction.atomic
def promote_one(pk):
    if not configured():
        raise ValueError('Notification storage unavailable')
    row = UnmatchedGoogleNotificationM01.objects.select_for_update().filter(pk=pk, sandbox=settings.DEBUG, state='waiting', due_at__lte=timezone.now()).first()
    if not row:
        return 'skipped'
    now = timezone.now()
    receipt = CommerceReceiptM01.objects.filter(provider='google', reference=row.token_digest, sandbox=row.sandbox).first()
    if receipt is None:
        if now-row.created_at >= MAX_WAIT:
            row.state = 'review'; row.ciphertext = ''
        else:
            row.attempts += 1; row.due_at = now+waiting_delay(row.attempts)
        row.save(update_fields=['state','ciphertext','attempts','due_at','updated_at'])
        return row.state
    try:
        # Recheck authenticated ciphertext against the independently bound receipt.
        unseal(settings.CW_GOOGLE_RTDN_ENCRYPTION_KEY, row.ciphertext, receipt.reference)
        target, _ = GoogleNotificationM01.objects.get_or_create(event_key=row.event_key, defaults={
            'receipt': receipt, 'ciphertext': row.ciphertext, 'kind': row.kind, 'due_at': now})
        if target.receipt_id != receipt.pk or target.kind != row.kind:
            raise ValueError('Notification identity conflict')
    except ValueError:
        row.state = 'review'; row.save(update_fields=['state','updated_at']); return 'review'
    row.state = 'promoted'; row.ciphertext = ''; row.save(update_fields=['state','ciphertext','updated_at'])
    return 'promoted'


def reconcile(limit=10):
    if type(limit) is not int or not 1<=limit<=30 or not configured():
        raise ValueError('Notification storage unavailable')
    ids = list(UnmatchedGoogleNotificationM01.objects.filter(sandbox=settings.DEBUG,state='waiting',due_at__lte=timezone.now()).order_by('due_at','pk').values_list('pk',flat=True)[:limit])
    return dict(Counter(promote_one(pk) for pk in ids))
