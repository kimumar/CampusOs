"""Environment-bound unmatched RTDN identity and replay rules."""
from datetime import timedelta
from .rtdn_queue_rules_m01 import event_key
from .commerce_rules_m01 import token_digest

KINDS = frozenset(('subscriptionNotification', 'voidedPurchaseNotification'))
MAX_WAIT = timedelta(days=30)


def validate_message(message, subscription):
    if not isinstance(message, dict) or message.get('kind') not in KINDS:
        raise ValueError('Unsupported unmatched notification')
    digest = token_digest(message.get('token'))
    if digest != message.get('digest'):
        raise ValueError('Notification token mismatch')
    return event_key(subscription, message.get('message_id')), digest


def matching_identity(row, *, digest, sandbox, kind):
    if (row.token_digest != digest or row.sandbox is not sandbox or row.kind != kind):
        raise ValueError('Notification identity conflict')


def waiting_delay(attempt):
    if type(attempt) is not int or attempt < 1:
        raise ValueError('Invalid retry attempt')
    return timedelta(seconds=min(86400, 300 * 2 ** min(attempt-1, 9)))
