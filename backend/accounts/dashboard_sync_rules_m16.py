"""Pure rules for versioned, no-store dashboard snapshots."""
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID
import hashlib
import json

SCHEMA_VERSION = 1
DEFAULT_STALE_SECONDS = 60


def json_safe(value):
    """Normalize database-native values to the exact JSON representation returned by DRF."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (Decimal, UUID)):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise ValueError('Unsupported dashboard value type: ' + type(value).__name__)


def snapshot_digest(payload):
    if not isinstance(payload, dict):
        raise ValueError('Dashboard snapshot must be an object')
    clean = {key: value for key, value in payload.items() if key != 'snapshot_sha256'}
    try:
        encoded = json.dumps(json_safe(clean), sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (TypeError, ValueError) as exc:
        raise ValueError('Dashboard snapshot is not JSON serializable') from exc
    return hashlib.sha256(encoded).hexdigest()


def freshness(generated_at, now=None, max_age_seconds=DEFAULT_STALE_SECONDS):
    if not isinstance(generated_at, datetime) or generated_at.tzinfo is None:
        return 'unknown'
    if type(max_age_seconds) is not int or not 1 <= max_age_seconds <= 3600:
        raise ValueError('Invalid dashboard freshness interval')
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or generated_at > now:
        return 'unknown'
    return 'fresh' if (now - generated_at).total_seconds() <= max_age_seconds else 'stale'


def bounded_rows(value, maximum=100):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError('Dashboard row limit outside supported bounds')
    return value
