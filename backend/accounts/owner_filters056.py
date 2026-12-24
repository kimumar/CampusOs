"""Bounded presentation filters; never authorization or arbitrary ORM lookup input."""
from urllib.parse import urlencode
from datetime import timedelta
import re
WINDOWS = {'7': 'Last 7 days', '30': 'Last 30 days', '90': 'Last 90 days', 'all': 'All recorded time'}
THEMES = ('system', 'light', 'dark')
STATUS_GROUPS = {
    'opportunities': ('saved','preparing','applied','accepted','rejected','withdrawn'),
    'events': ('pending','running','done','dead'),
    'subscriptions': ('verified','unverified'),
    'commissions': ('paid','pending'),
    'support': ('resolved','open'),
    'devices': ('active','revoked'),
}

ACADEMIC_SCOPE = ("academic","registry","membership","circles","institution_sources")

def university_code(raw):
    return raw if isinstance(raw,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}",raw) else ""

def parse(query):
    window=query.get('window','30'); theme=query.get('theme','system')
    return {'window': window if window in WINDOWS else '30', 'theme': theme if theme in THEMES else 'system', 'university': university_code(query.get('university',''))}

def period(qs, field, filters, now):
    qs=qs.filter(**{field+'__lte':now})
    if filters['window']!='all': qs=qs.filter(**{field+'__gte':now-timedelta(days=int(filters['window']))})
    return qs

def link(url, filters, scope=False, **extra):
    values={k:v for k,v in filters.items() if k in ('window','theme') and v!=parse({})[k]}
    if scope and filters.get("university"): values["university"]=filters["university"]
    values.update(extra)
    return url+('?' + urlencode(values) if values else '')

def status_for(board, raw):
    return raw if raw in STATUS_GROUPS.get(board,()) else ''
