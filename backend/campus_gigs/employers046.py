"""Persistent employer/source intelligence backed by the existing permission registry."""
from urllib.parse import urlsplit
from collections import Counter

ATS={'greenhouse','lever','ashby','workable','smartrecruiters','recruitee','personio','structured'}
def identity(method,url,official=''):
    p=urlsplit(official or url)
    if not p.hostname:return ''
    if official:return p.hostname.lower().removeprefix('www.')
    if method in {'greenhouse','lever','ashby','workable','smartrecruiters'}:
        return method+':'+p.path.strip('/').split('/')[0].casefold()
    return p.hostname.lower().removeprefix('www.')

def directory(rows):
    employers={};providers=Counter()
    for row in rows:
        method=row['method'];providers[method]+=1
        if method not in ATS:continue
        key=identity(method,row['url'],row.get('official',''))
        if not key:continue
        item=employers.setdefault(key,{'sources':0,'approved':False,'operational':False,'qualified':0})
        item['sources']+=1;item['approved']|=bool(row['approved']);item['operational']|=row['status']=='operational' and bool(row['approved']);item['qualified']+=row.get('qualified',0) or 0
    return {'employer_identities':len(employers),'approved_employer_identities':sum(x['approved'] for x in employers.values()),'operational_employer_identities':sum(x['operational'] for x in employers.values()),'providers':dict(providers)}

def registry_rows(limit=None):
    from .models import SourceEvidence037
    from django.utils import timezone
    now=timezone.now()
    rows=SourceEvidence037.objects.values('source_id','source__access_method','source__base_url','source__enabled','source__distribution_permitted','source__terms_checked_at','permission_expires','official_employer_url','status','qualified_count').order_by('source_id')
    if limit is not None:rows=rows[:limit]
    rows=rows.iterator(chunk_size=500)
    return ({'source_id':r['source_id'],'method':r['source__access_method'],'url':r['source__base_url'],'official':r['official_employer_url'],'status':r['status'],'qualified':r['qualified_count'],'approved':r['source__enabled'] and r['source__distribution_permitted'] and r['source__terms_checked_at'] and (not r['permission_expires'] or r['permission_expires']>now)} for r in rows)

def bottlenecks(counters):
    raw=counters.get('raw',0);pub=counters.get('new_primary',0);reasons=[]
    if raw<500:reasons.append('expand_employer_inventory')
    if counters.get('deferred_budget',0)>max(20,pub):reasons.append('prioritize_unprocessed_candidates')
    if counters.get('duplicate',0)>max(20,pub):reasons.append('explore_new_employers')
    if counters.get('link_unverified',0)>max(20,pub):reasons.append('review_verification_failures')
    if counters.get('failed_sources',0)>3:reasons.append('source_health_recovery')
    return reasons


def snapshot():
    return directory(registry_rows())


def sync_registry(path, rows):
    """Atomic, rebuildable relational cache; not an authority for permissions or eligibility."""
    import sqlite3
    from datetime import datetime,timezone
    from pathlib import Path
    rows=list(rows);stamp=datetime.now(timezone.utc).isoformat()
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(str(path),timeout=10)
    try:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('CREATE TABLE IF NOT EXISTS employer (identity TEXT PRIMARY KEY, identity_basis TEXT NOT NULL, last_seen TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS employer_source (source_id INTEGER PRIMARY KEY, employer_identity TEXT NOT NULL REFERENCES employer(identity), provider TEXT NOT NULL, board_url TEXT NOT NULL, approved INTEGER NOT NULL, status TEXT NOT NULL, qualified_count INTEGER NOT NULL)')
        with db:
            db.execute('DELETE FROM employer_source')
            for row in rows:
                if row['method'] not in ATS:continue
                key=identity(row['method'],row['url'],row.get('official',''))
                if not key:continue
                basis='official_domain' if row.get('official') else 'provider_board'
                db.execute('INSERT INTO employer VALUES (?,?,?) ON CONFLICT(identity) DO UPDATE SET last_seen=excluded.last_seen,identity_basis=excluded.identity_basis',(key,basis,stamp))
                db.execute('INSERT INTO employer_source VALUES (?,?,?,?,?,?,?)',(row['source_id'],key,row['method'],row['url'],int(bool(row['approved'])),row['status'],row.get('qualified') or 0))
            # Preserve employer identity history but remove stale source relationships.
            return {'employers':db.execute('SELECT COUNT(*) FROM employer').fetchone()[0],'current_source_links':db.execute('SELECT COUNT(*) FROM employer_source').fetchone()[0]}
    finally:db.close()


def refresh_registry():
    import os
    from pathlib import Path
    if os.environ.get('CW_TEST_DB'):return {'skipped':'Isolated regression'}
    portable=os.environ.get('CW_STATE_DIR')
    if portable:
        from .legacy_fence_r98 import fenced_atomic
        with fenced_atomic():return sync_registry(Path(portable)/'employer_registry046c.sqlite3',registry_rows())
    local=os.environ.get('LOCALAPPDATA')
    if not local:return {'skipped':'No portable state directory configured'}
    from .legacy_fence_r98 import fenced_atomic
    with fenced_atomic():return sync_registry(Path(local)/'CampusWalkWorker038'/'employer_registry046c.sqlite3',registry_rows())
