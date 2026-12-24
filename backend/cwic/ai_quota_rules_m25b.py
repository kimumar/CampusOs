"""Pure policy rules for M25B shared Campus AI quotas and compute lanes."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import hashlib
import hmac
import uuid

LAGOS = ZoneInfo('Africa/Lagos')
CORE_DAILY_FREE = 30
CORE_DAILY_PLUS = 150
CORE_STORAGE_MAX = 500
FREE_PROMO_DAILY = 0
FREE_PROMO_MONTHLY = 0
PLUS_GENERATION_DAILY = 10
PLUS_GENERATION_MONTHLY = 200
GLOBAL_ALLOCATION_PERCENT = {
    'paid_academic': 80,
    # R286-OWNER1: preserve the historical lane key, no new allocation.
    'free_promo': 0,
    'career_discovery': 10,
}
REQUEST_HASH_LIMITS = {
    'core_daily': CORE_STORAGE_MAX,
    'generation_daily': PLUS_GENERATION_DAILY,
    'generation_monthly': PLUS_GENERATION_MONTHLY,
}


def windows(now):
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('An aware server timestamp is required.')
    local = now.astimezone(LAGOS)
    day = local.date()
    month = day.replace(day=1)
    next_day = day + timedelta(days=1)
    next_month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    return {
        'day': day,
        'month': month,
        'next_day': next_day,
        'next_month': next_month,
        'local': local,
    }


def canonical_request_id(value):
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError('A canonical request id is required.')
    try:
        parsed = uuid.UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise ValueError('A canonical request id is required.') from None
    if str(parsed) != value:
        raise ValueError('A canonical request id is required.')
    return value


def require_request_id(value):
    """Validate a client-supplied idempotency key; never invent one at an HTTP boundary."""
    if value is None or value == '':
        raise ValueError('Idempotency-Key header is required for this request.')
    return canonical_request_id(value)


def request_hash(secret, account, domain, request_id, payload=None):
    """Bind one idempotency key to one account/domain, independent of payload.

    Reusing a key with modified content remains a replay, not a new allowance.
    Only the keyed digest is persisted; no prompt, transcript or request body is stored.
    """
    if not isinstance(secret, str) or len(secret) < 16:
        raise ValueError('Quota hashing secret unavailable.')
    if not isinstance(account, str) or not account or len(account) > 128:
        raise ValueError('Invalid quota account.')
    if domain not in {'core', 'generation'}:
        raise ValueError('Invalid quota request domain.')
    request_id = canonical_request_id(request_id)
    message = f'campus-walk:m25b:{domain}:{account}:{request_id}'.encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def lane_allocation(safe_daily_seconds, lane):
    if type(safe_daily_seconds) is not int or not 1 <= safe_daily_seconds <= 86400:
        raise ValueError('Verified daily capacity required.')
    if lane not in GLOBAL_ALLOCATION_PERCENT:
        raise ValueError('Unknown inference allocation lane.')
    return safe_daily_seconds * GLOBAL_ALLOCATION_PERCENT[lane] // 100


def validate_global_lane_state(rows, current_window):
    """Validate every shared lane window before calculating any reservation.

    A future-dated lane must fail closed; ignoring it would silently treat a
    clock regression or corrupted row as a fresh daily allowance.
    """
    if type(current_window) is not int or current_window < 0:
        raise ValueError('Invalid shared inference window.')
    if not isinstance(rows, dict) or set(rows) != set(GLOBAL_ALLOCATION_PERCENT):
        raise ValueError('Incomplete shared inference lane state.')
    result = {}
    for lane, state in rows.items():
        if not isinstance(state, (tuple, list)) or len(state) != 2:
            raise ValueError('Invalid shared inference lane state.')
        window, used = state
        if (type(window) is not int or window < 0 or window > current_window or
                type(used) is not int or used < 0):
            raise ValueError('Shared inference lane clock or counter requires review.')
        result[lane] = used if window == current_window else 0
    return result


def quota_limits(tier):
    if tier == 'plus':
        return {'core_daily': CORE_DAILY_PLUS, 'generation_daily': PLUS_GENERATION_DAILY,
                'generation_monthly': PLUS_GENERATION_MONTHLY}
    if tier == 'free':
        return {'core_daily': CORE_DAILY_FREE, 'generation_daily': FREE_PROMO_DAILY,
                'generation_monthly': FREE_PROMO_MONTHLY}
    raise ValueError('Unknown Campus AI tier.')


def next_reset_seconds(now, reset_date):
    if not isinstance(now, datetime) or now.tzinfo is None or not isinstance(reset_date, date):
        raise ValueError('Invalid quota reset clock.')
    reset = datetime.combine(reset_date, datetime.min.time(), tzinfo=LAGOS)
    return max(1, int((reset - now.astimezone(LAGOS)).total_seconds() + 0.999999))


def reserve_decision(used, limit, request_hash_value, existing_hashes, kind='core_daily'):
    """Return replay/new decision without mutating caller-owned data."""
    if type(used) is not int or used < 0 or type(limit) is not int or limit < 1:
        raise ValueError('Invalid quota bucket.')
    hash_limit = REQUEST_HASH_LIMITS.get(kind)
    if hash_limit is None or not isinstance(existing_hashes, list) or len(existing_hashes) > hash_limit:
        raise ValueError('Invalid quota idempotency index.')
    if request_hash_value in existing_hashes:
        return 'replay'
    if used >= limit:
        return 'exhausted'
    return 'reserve'
