"""Reviewed, code-only feature registration. Never load authorization from remote configuration.
Feature switches only restrict; resource/audience checks stay in the owning module.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Feature:
    key: str
    tier: str
    owner_board: str
    root: str = ''
    switchable: bool = False
    notification: str = ''
    signal: str = ''
    identity: str = ''

CATALOGUE = (
    Feature('account','free','accounts'),
    Feature('academics','academic','academic'),
    Feature('pulse','academic','academic'),
    Feature('gigs','paid','jobs'),
    Feature('cv','paid','jobs'),
    Feature('connect','free','notices','connect',True,'connect','connect.announcement.published','announcement_id'),
    Feature('connect_integration','academic','academic',switchable=True),
    Feature('circles','free','circles','circles',True,'circle','circle.session.scheduled','session_id'),
    Feature('opportunities','paid','opportunities','opportunities',True,'opportunity','opportunity.deadline.approaching','opportunity_id'),
    Feature('worklife','free','worklife','worklife',True),
)
# Existing authenticated infrastructure routes; individual endpoints still authorize.
UTILITY_ROOTS = ('search','notices','policies','inbox','privacy','notifications','push')

def validate(rows=CATALOGUE, board_keys=None):
    import re
    keys=set(); roots=set(UTILITY_ROOTS); categories=set(); signals=set()
    for f in rows:
        if not re.fullmatch(r'[a-z][a-z0-9_]{0,39}',f.key) or f.key in keys or f.tier not in {'free','academic','paid'} or not f.owner_board:
            raise ValueError('Invalid or duplicate feature')
        if board_keys is not None and f.owner_board not in board_keys:raise ValueError('Unknown owner board')
        keys.add(f.key)
        if f.root:
            if not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}',f.root) or f.root in roots:raise ValueError('Invalid or duplicate route root')
            roots.add(f.root)
        if any((f.notification,f.signal,f.identity)):
            if not all((f.notification,f.signal,f.identity,f.root)) or f.notification in categories or f.signal in signals:raise ValueError('Incomplete or duplicate notification contract')
            categories.add(f.notification);signals.add(f.signal)
    return True

validate()
BY_KEY={f.key:f for f in CATALOGUE}
from accounts.remote_enforcement_rules_r36 import ACADEMIC_SWITCHES
SWITCHABLE=frozenset(f.key for f in CATALOGUE if f.switchable)|ACADEMIC_SWITCHES|{'academics','pulse','gigs','cv'}
NOTIFICATIONS=frozenset(f.notification for f in CATALOGUE if f.notification)
SIGNALS={f.signal:(f.key,f.notification,f.identity) for f in CATALOGUE if f.signal}

def tier_features(tier):return frozenset(f.key for f in CATALOGUE if f.tier==tier)
