"""Full logical SQLite identity for pre-restart comparisons only.
Never authorizes a post-restart rollback. Includes bookkeeping, schema, sequence,
row identity and typed values; rejects virtual tables and ambiguous schemas.
"""
import hashlib
import json
import sqlite3
import struct
from contextlib import closing
from pathlib import Path
from rehearse_m01_migration import integrity, quote


def encoded(value):
    if value is None: return ['null']
    if type(value) is int: return ['integer', str(value)]
    if type(value) is float: return ['real', struct.pack('>d', value).hex()]
    if type(value) is str: return ['text', value]
    if type(value) is bytes: return ['blob', value.hex()]
    raise ValueError('Unexpected SQLite value type')


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, separators=(',', ':'), sort_keys=True).encode()).hexdigest()


def identity(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=10)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        integrity(db)
        schema=list(db.execute('SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name'))
        tables={}
        for _,name,kind,_,wr,_ in db.execute('PRAGMA main.table_list'):
            if name=='sqlite_schema':continue
            if kind in ('virtual','shadow'):raise ValueError('Virtual table identity not certified')
            if kind!='table':continue
            cols=list(db.execute('PRAGMA main.table_xinfo('+quote(name)+')'))
            names=[r[1] for r in cols]
            # Include rowid where it exists. If all aliases are hidden by user
            # columns, refuse the logical fallback instead of silently omitting it.
            alias=None if wr else next((a for a in ('rowid','_rowid_','oid') if a.casefold() not in {n.casefold() for n in names}),None)
            if not wr and alias is None:raise ValueError('Unobservable SQLite rowid')
            projection=([alias] if alias else [])+[quote(n) for n in names]
            if not projection:raise ValueError('Empty table projection')
            hashes=sorted(digest([encoded(v) for v in row]) for row in db.execute('SELECT '+','.join(projection)+' FROM '+quote(name)))
            tables[name]={'columns':cols,'rows':len(hashes),'sha256':digest(hashes),'without_rowid':bool(wr)}
        result={'schema':schema,'tables':tables,'pragmas':{p:db.execute('PRAGMA '+p).fetchone()[0] for p in ('user_version','application_id','encoding','auto_vacuum')}}
        return digest(result)


def require_pre_restart_match(observed, expected):
    if identity(observed)!=identity(expected):raise RuntimeError('Database logical drift before restart intent; retain maintenance')
    return True
