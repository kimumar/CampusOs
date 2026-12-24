"""Pure M26A identity and integer-kobo commission rules."""
import hashlib
import re

UNIVERSITY_AD_RENEWAL_BPS = 2500
UNIVERSITY_AD_RENEWAL_MONTHS = 4  # historical R166 contracts only
UNIVERSITY_AD_INITIAL_KOBO = 200000
UNIVERSITY_AD_RENEWAL_LIMIT = 4
UNIVERSITY_AD_POLICY_V3 = "R173-count-v3"
UNIVERSITY_AD_POLICY_LEGACY = "R166-window"
UNIVERSITY_AD_POLICY_EVENT = "business.uad02_policy_r173"
MAX_IDENTITY_REFERENCE = 120


def identity_digest(reference):
    """Hash a canonical owner-reviewed business reference; never return raw identity."""
    if not isinstance(reference, str) or len(reference) > MAX_IDENTITY_REFERENCE:
        raise ValueError('Verified business identity reference required')
    canonical = re.sub(r'[^A-Z0-9]', '', reference.upper())
    if not 12 <= len(canonical) <= MAX_IDENTITY_REFERENCE:
        raise ValueError('Business identity reference must contain at least twelve letters or digits')
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def product_type(kind, university_id, university_ad_quote=None):
    if university_ad_quote is not None:
        if kind not in ('campus_business','event') or university_id is None:
            raise ValueError('Invalid university advertisement product')
        return 'university_ad' 
    if kind == 'campus_business':
        return 'listing'
    if kind == 'event':
        return 'university_ad' if university_id is not None else 'listing'
    return None


def listing_commission(ordinal, initial_kobo, renewal_kobo, renewal_limit):
    if type(ordinal) is not int or ordinal < 1:
        raise ValueError('Positive listing payment ordinal required')
    for amount in (initial_kobo, renewal_kobo):
        if type(amount) is not int or amount < 0:
            raise ValueError('Non-negative integer-kobo commission required')
    if type(renewal_limit) is not int or not 0 <= renewal_limit <= 120:
        raise ValueError('Invalid listing renewal cap')
    if ordinal == 1:
        return initial_kobo, 'initial'
    if ordinal <= renewal_limit + 1:
        return renewal_kobo, 'renewal'
    return 0, 'cap_exhausted'


def university_ad_commission(gross_kobo, ordinal, settled_at, window_start, window_end, bps=UNIVERSITY_AD_RENEWAL_BPS):
    """Historical R166 frozen contractual window only; never use for new R173 terms."""
    if type(gross_kobo) is not int or gross_kobo <= 0:
        raise ValueError('Positive settled campaign amount required')
    if type(ordinal) is not int or ordinal < 1:
        raise ValueError('Positive campaign payment ordinal required')
    if type(bps) is not int or not 0 <= bps <= 10000:
        raise ValueError('Invalid commission basis points')
    if ordinal == 1:
        return 0, settled_at, None, 'initial'
    if window_start is None or window_end is None or settled_at is None:
        raise ValueError('Initial settled payment window required')
    if settled_at < window_end:
        return gross_kobo * bps // 10000, window_start, window_end, 'renewal'
    return 0, window_start, window_end, 'window_expired'


def proportional_reversal(gross_kobo, commission_kobo, returned_kobo, prior_reversed_kobo):
    values = (gross_kobo, commission_kobo, returned_kobo, prior_reversed_kobo)
    if any(type(value) is not int or value < 0 for value in values) or gross_kobo <= 0 or commission_kobo > gross_kobo:
        raise ValueError('Invalid campaign commission reversal inputs')
    if returned_kobo > gross_kobo or prior_reversed_kobo > commission_kobo:
        raise ValueError('Campaign reversal exceeds original payment or commission')
    target = commission_kobo * returned_kobo // gross_kobo
    return target, max(0, target - prior_reversed_kobo)


def university_ad_count_commission(gross_kobo, ordinal):
    """Approved R173 v3 prospective policy. No time-window eligibility."""
    if type(gross_kobo) is not int or gross_kobo <= 0:
        raise ValueError('Positive settled campaign amount required')
    if type(ordinal) is not int or ordinal < 1:
        raise ValueError('Positive campaign payment ordinal required')
    if ordinal == 1:
        if gross_kobo < UNIVERSITY_AD_INITIAL_KOBO:
            raise ValueError('Fixed initial commission exceeds settled amount')
        return UNIVERSITY_AD_INITIAL_KOBO, 'initial'
    if ordinal <= UNIVERSITY_AD_RENEWAL_LIMIT + 1:
        return gross_kobo * UNIVERSITY_AD_RENEWAL_BPS // 10000, 'renewal'
    return 0, 'cap_exhausted'


def university_ad_policy_version(campaign_created_at, effective_at):
    """Pre-cutover signed/submitted terms remain historical, including late settlement."""
    for dt in (campaign_created_at, effective_at):
        if dt is None or dt.tzinfo is None or dt.utcoffset() is None:
            raise ValueError('Verified timezone-aware policy boundary required')
    return UNIVERSITY_AD_POLICY_V3 if campaign_created_at >= effective_at else UNIVERSITY_AD_POLICY_LEGACY


def remaining_university_renewals(ordinal):
    if type(ordinal) is not int or ordinal < 1:
        raise ValueError('Positive verified ordinal required')
    return max(0, UNIVERSITY_AD_RENEWAL_LIMIT + 1 - ordinal)


def historical_remaining_renewals(metadata,ordinal):
    """Historical display only. Never reconstruct vested terms from defaults."""
    if type(metadata) is not dict or type(ordinal) is not int or ordinal<1 or metadata.get('commission_policy_version')!=UNIVERSITY_AD_POLICY_V3:return None
    recorded=metadata.get('remaining_renewals');terms=metadata.get('university_ad_terms')
    if terms is not None:
        from .university_ad_config_rules_r176 import remaining
        try:computed=remaining(terms,ordinal)
        except ValueError:return None
        return computed if recorded is None or type(recorded) is int and recorded==computed else None
    return recorded if type(recorded) is int and 0<=recorded<=120 else None
