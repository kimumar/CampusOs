"""Shared deterministic policy primitives. No persistence or network side effects."""
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

PREMIUM = frozenset({'gigs','opportunities','circles','connect_integration'})
FREE = frozenset({'connect','worklife'})

def entitled(feature, *, verified, active, premium):
    return bool(verified and active and (feature in FREE or (feature in PREMIUM and premium)))

from accounts.reward_policy050 import add_months, round_kobo, extended_reward, capped_reward

def announcement_allowed(member, audience):
    """Match authoritative canonical IDs, not editable names or request parameters."""
    if not member.get('verified') or not member.get('university') or member.get('university')!=audience.get('university'):
        return False
    if not audience.get('department') or not audience.get('level') or audience.get('faculty') or audience.get('course'):
        return False
    return audience['department']==member.get('department') and audience['level']==member.get('level')

def circle_allowed(member, department, compatible_pairs, university=None):
    if not member.get('verified') or not member.get('department') or not department:
        return False
    if university is not None and member.get('university')!=university: return False
    own=member['department']
    return own==department or frozenset((own,department)) in compatible_pairs

def safe_worklife_url(url):
    try:
        if not isinstance(url,str) or len(url)>2048 or any(ord(c)<33 or ord(c)==127 for c in url) or '\\' in url: return False
        p=urlsplit(url)
        return p.scheme=='https' and p.netloc=='worklife-tools.online' and not p.fragment and not p.query and p.path.startswith('/') and not p.path.startswith('//')
    except (ValueError,TypeError): return False

def retry_delay(attempt, *, base=30, ceiling=3600, max_attempts=6):
    if type(attempt) is not int or attempt<1 or not 1<=max_attempts<=30 or not 1<=base<=ceiling: raise ValueError('Invalid retry policy')
    return None if attempt>=max_attempts else min(ceiling,base*2**(attempt-1))

def balanced_posting(lines):
    """Reject fractional or unbalanced minor-unit accounting entries."""
    if len(lines)<2: raise ValueError('At least two ledger lines required')
    debit=credit=0
    for account,d,c in lines:
        if not isinstance(account,str) or not account or type(d) is not int or type(c) is not int or min(d,c)<0 or bool(d)==bool(c):
            raise ValueError('Invalid ledger line')
        debit+=d;credit+=c
    if debit!=credit: raise ValueError('Unbalanced journal')
    return debit

def offline_expiry(now, paid_until, *, lifetime=False, hours=48):
    if now.tzinfo is None or now.utcoffset() is None or type(hours) is not int or not 1<=hours<=720: raise ValueError('Invalid authorization clock or duration')
    if lifetime: return now+timedelta(hours=hours)
    if paid_until is None or paid_until.tzinfo is None or paid_until.utcoffset() is None or paid_until<=now: raise ValueError('No active entitlement')
    return min(paid_until,now+timedelta(hours=hours))
