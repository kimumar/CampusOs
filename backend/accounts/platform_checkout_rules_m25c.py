"""Pure, fail-closed platform checkout policy for M25C.

This policy controls only initiation of new Google Play purchases and the
consumption-only text instruction. It deliberately does not control receipt
verification, restore, renewals, refunds, historical records or entitlements.
"""
from ipaddress import ip_address
from urllib.parse import urlsplit

PLAY_PURCHASE_MODES = frozenset({'billing', 'consumption_only'})


def validate_play_purchase_mode(value):
    if not isinstance(value, str) or value not in PLAY_PURCHASE_MODES:
        raise ValueError('CW_GOOGLE_PLAY_PURCHASE_MODE must be billing or consumption_only')
    return value


def verified_public_origin(value):
    """Return a plain-text HTTPS origin only for a real configured public host."""
    if not isinstance(value, str) or not value or len(value) > 512:
        return None
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        if (parsed.scheme != 'https' or not host or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path not in ('', '/')
                or parsed.port not in (None, 443)):
            return None
        host = host.rstrip('.').lower()
        if not host or '.' not in host or host.endswith(('.localhost', '.local', '.invalid', '.test', '.example')):
            return None
        try:
            ip_address(host)
            return None
        except ValueError:
            pass
        if any(not part or len(part) > 63 or part.startswith('-') or part.endswith('-')
               or not all(ch.isalnum() or ch == '-' for ch in part)
               for part in host.split('.')):
            return None
        return 'https://' + host
    except (TypeError, ValueError):
        return None


def google_play_purchase_policy(*, distribution, mode, public_url):
    """New Google Play purchases are only initiated from a Play billing build.

    Non-Play distributions retain the existing Google verification/restore
    adapter if configured, but cannot start a new Play purchase. In
    consumption-only Play mode, a verified origin may be shown as ordinary
    text; callers must not turn it into an actionable link.
    """
    mode = validate_play_purchase_mode(mode)
    if distribution != 'store':
        return {
            'mode': 'not_applicable',
            'new_purchases_allowed': False,
            'website_upgrade_origin': None,
        }
    if mode == 'consumption_only':
        return {
            'mode': 'consumption_only',
            'new_purchases_allowed': False,
            'website_upgrade_origin': verified_public_origin(public_url),
        }
    return {
        'mode': 'billing',
        'new_purchases_allowed': True,
        'website_upgrade_origin': None,
    }
