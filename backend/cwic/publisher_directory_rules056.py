"""Pure validation for opt-in directory discovery. No inferred distribution rights."""
import hashlib
import json
import re
from urllib.parse import urlsplit
from .autonomous_source_rules056 import grants
from .source_fetch051 import validate_url

MANIFEST_PATH = '/.well-known/campuswalk-career.json'
MAX_DIRECTORIES = 4
MAX_PUBLISHERS = 12
MAX_DOCUMENT = 128 * 1024


def host_name(value):
    if not isinstance(value, str) or len(value) > 253 or '.' not in value or not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', value):
        raise ValueError('Invalid exact host')
    if any(not p or len(p) > 63 or p.startswith('-') or p.endswith('-') for p in value.split('.')) or not re.search(r'[a-z]', value.split('.')[-1]):
        raise ValueError('Invalid DNS host')
    return value


def digest_url(url):
    return hashlib.sha256(url.encode()).hexdigest()


def directory_urls(raw):
    if not raw:
        return []
    if len(raw) > 8192:
        raise ValueError('Directory configuration exceeds bound')
    values = json.loads(raw)
    if not isinstance(values, list) or len(values) > MAX_DIRECTORIES or any(not isinstance(v, str) for v in values):
        raise ValueError('Invalid trusted directory list')
    if len(set(values)) != len(values):
        raise ValueError('Duplicate directory')
    for url in values:
        u = urlsplit(url)
        host = host_name(u.hostname)
        validate_url(url, {host})
        if u.query or u.fragment or not u.path or url != 'https://' + host + u.path or not re.fullmatch(r'/[A-Za-z0-9/_.~-]+', u.path) or any(p in ('.','..') for p in u.path.split('/')) or '//' in u.path:
            raise ValueError('Exact public directory URL required')
    return values


def document(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_DOCUMENT:
        raise ValueError('Oversized discovery document')
    def unique(items):
        out = {}
        for k, v in items:
            if k in out:
                raise ValueError('Duplicate JSON field')
            out[k] = v
        return out
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique)


def directory_rows(raw):
    data = document(raw)
    if not isinstance(data, dict) or set(data) != {'schema', 'publishers'} or type(data['schema']) is not int or data['schema'] != 1 or not isinstance(data['publishers'], list) or len(data['publishers']) > MAX_PUBLISHERS:
        raise ValueError('Invalid trusted directory document')
    seen = set()
    out = []
    for row in data['publishers']:
        if not isinstance(row, dict) or set(row) != {'publisher','host','manifest_url'}:
            raise ValueError('Invalid directory identity')
        host = host_name(row['host'])
        if host in seen or not isinstance(row['publisher'], str) or not 3 <= len(row['publisher']) <= 120 or row['manifest_url'] != 'https://' + host + MANIFEST_PATH:
            raise ValueError('Invalid publisher identity or manifest endpoint')
        seen.add(host)
        out.append(row)
    return out


def manifest_rows(raw, identity, now):
    data = document(raw)
    if not isinstance(data, dict) or set(data) != {'schema','publisher','automated_retrieval','listing_redistribution','grants'} or type(data['schema']) is not int or data['schema'] != 1 or data['publisher'] != identity['publisher'] or data['automated_retrieval'] is not True or data['listing_redistribution'] is not True:
        raise ValueError('Explicit matching publisher consent required')
    rows = data['grants']
    if not isinstance(rows, list) or not 1 <= len(rows) <= 4:
        raise ValueError('Invalid publisher manifest grants')
    for row in rows:
        if not isinstance(row, dict) or row.get('publisher') != identity['publisher'] or row.get('host') != identity['host'] or row.get('permission_url') != identity['manifest_url'] or not isinstance(row.get('seeds'), list) or len(row['seeds']) > 5:
            raise ValueError('Manifest grant must be same-host and bounded')
    active = grants(json.dumps(rows), now)
    # Return original declarations only, so refreshes cannot change their evidence digest.
    return [{k: v for k, v in p.items() if k not in ('expiry','digest')} for p in active]


def overlap(a,b):
    return a['domain'] == b['domain'] and a['host'] == b['host'] and (a['path_prefix'].startswith(b['path_prefix']) or b['path_prefix'].startswith(a['path_prefix']))


def merge_policies(explicit, discovered):
    """Explicit reviewed grants win. Conflicting automatic scopes fail closed."""
    unique = {p['digest']: p for p in discovered}
    candidates = [p for p in unique.values() if not any(overlap(p,q) for q in explicit)]
    return explicit + [p for p in candidates if not any(p['digest'] != q['digest'] and overlap(p,q) for q in candidates)]
