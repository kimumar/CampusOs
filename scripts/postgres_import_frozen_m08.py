"""Import an already-migrated frozen SQLite snapshot into the new Compose DB.
Only the bootstrap-import coordinator may invoke this with a reviewed cold snapshot.
No existing target data is overwritten, no provider calls or traffic switch here.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from postgres_transfer_m08 import transfer
from rehearse_m01_migration import configure, sqlite_copy
from m01_install_transaction import check_db, sha


def frozen_source(path, expected):
    path=Path(path)
    if not re.fullmatch(r'[a-f0-9]{64}',expected) or not path.is_file() or path.is_symlink():
        raise ValueError('Expected frozen regular SQLite snapshot and SHA256')
    if any(Path(str(path)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
        raise ValueError('SQLite snapshot sidecars present')
    if sha(path)!=expected: raise ValueError('SQLite snapshot fingerprint mismatch')
    check_db(path)
    return path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--snapshot',required=True,type=Path);p.add_argument('--sha256',required=True)
    a=p.parse_args()
    snapshot=frozen_source(a.snapshot,a.sha256)
    if os.environ.get('CW_DB_HOST')!='db' or os.environ.get('CW_PRIVATE_DB_NETWORK')!='1' or os.environ.get('CW_DB_SSLMODE')!='disable':
        raise ValueError('Expected private Compose PostgreSQL destination')
    dest={k:os.environ['CW_DB_'+k] for k in ('NAME','USER','PASSWORD')}
    if not dest['NAME'] or not dest['USER'] or not dest['PASSWORD']:raise ValueError('Destination identity missing')
    with tempfile.TemporaryDirectory(prefix='cw-cold-import-') as tmp:
        root=Path(tmp);copy=root/'source.sqlite3';sqlite_copy(snapshot,copy)
        frozen_source(snapshot,a.sha256)
        configure(copy,root)
        sys.path.insert(0,'/app/backend')
        import django
        from django.conf import settings
        settings.DATABASES['cw_import']={'ENGINE':'django.db.backends.postgresql','NAME':dest['NAME'],'USER':dest['USER'],'PASSWORD':dest['PASSWORD'],'HOST':'db','PORT':5432,'OPTIONS':{'sslmode':'disable','connect_timeout':10},'CONN_MAX_AGE':0}
        django.setup()
        from django.db import connections
        try:
            result=transfer(connections['default'],connections['cw_import'])
            result['scope']='frozen source to new private Compose database; traffic not switched'
            result['source_sha256']=a.sha256
            # Per-table digests are deliberately not exported to shared logs.
            result.pop('row_digests',None)
            print(json.dumps(result,sort_keys=True))
        finally:connections.close_all()

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('Cold import failed; inspect private transaction evidence. Error class:',type(exc).__name__,file=sys.stderr)
        raise SystemExit(2)
