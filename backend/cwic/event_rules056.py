"""Pure bounded event contract. Payloads remain in the existing DomainEvent."""
import re
from .policy import retry_delay
MAX_ATTEMPTS=6
LEASE_SECONDS=120


def consumer_name(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,79}',value):
        raise ValueError('Invalid consumer name')
    return value


def batch_limit(value):
    if type(value) is not int or not 1<=value<=100:
        raise ValueError('Invalid event batch limit')
    return value


def failure_delay(attempt):
    return retry_delay(attempt,base=30,ceiling=3600,max_attempts=MAX_ATTEMPTS)

# These are invalidation hints, never authorization or permission to send content.
from .feature_catalogue056 import SIGNALS as NOTIFICATION_SIGNALS


def notification_signal(kind,version,payload):
    spec=NOTIFICATION_SIGNALS.get(kind)
    if not spec or type(version) is not int or version!=1 or not isinstance(payload,dict):return None
    feature,category,key=spec
    identity=payload.get(key)
    if type(identity) is not int or not 0<identity<2**63:return None
    return feature,category,identity
