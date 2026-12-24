"""Read-only native prerequisite probe. Does not install dependencies or authorize cutover."""
import argparse
import importlib
import importlib.metadata
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

# Gunicorn is a Linux production server, not a Windows validation prerequisite.
REQUIRED = {'Django':'django', 'djangorestframework':'rest_framework',
            'djangorestframework-simplejwt':'rest_framework_simplejwt',
            'django-cors-headers':'corsheaders', 'dj-database-url':'dj_database_url',
            'psycopg':'psycopg', 'cryptography':'cryptography', 'reportlab':'reportlab',
            'google-auth':'google.auth', 'requests':'requests', 'cbor2':'cbor2',
            'openpyxl':'openpyxl', 'Pillow':'PIL'}


def probe(database, locations, *, dependencies=True, package_bytes=0):
    blockers, warnings, versions, storage = [], [], {}, []
    database = Path(database).absolute()
    db_bytes = 0
    try:
        if not database.is_file() or database.is_symlink() or getattr(database.lstat(), 'st_file_attributes', 0) & 0x400:
            raise ValueError('Database must be a regular local file')
        with database.open('rb') as f:
            if f.read(16) != b'SQLite format 3\x00':
                raise ValueError('Unexpected SQLite header')
        with closing(sqlite3.connect(database.as_uri()+'?mode=ro', uri=True, timeout=5)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
            db_bytes = db.execute('PRAGMA page_count').fetchone()[0] * db.execute('PRAGMA page_size').fetchone()[0]
            if db.execute('PRAGMA quick_check(1)').fetchall() != [('ok',)]:
                blockers.append('SQLite quick integrity check failed')
            if db.execute('PRAGMA foreign_key_check').fetchone() is not None:
                blockers.append('SQLite foreign-key integrity check failed')
    except (OSError, ValueError, sqlite3.Error) as exc:
        blockers.append('SQLite read-only prerequisite failed: '+type(exc).__name__)
    for label, path in locations.items():
        try:
            usage = shutil.disk_usage(path)
            # Minimum working copies, not a guarantee of sufficient Gradle/cache space.
            minimum = max(64*1024**2, 3*db_bytes+2*package_bytes)
            storage.append({'role':label,'free_bytes':usage.free,'estimated_minimum_bytes':minimum})
            if usage.free < minimum:
                blockers.append('Insufficient minimum free space: '+label)
            elif usage.free < 8*1024**3:
                warnings.append('Less than 8 GiB available at '+label+'; Android build/cache may require more')
        except OSError:
            blockers.append('Cannot inspect available storage: '+label)
    if dependencies:
        for distribution, module in REQUIRED.items():
            try:
                versions[distribution] = importlib.metadata.version(distribution)
                importlib.import_module(module)
            except Exception as exc:
                blockers.append('Missing or unusable Python dependency: '+distribution+' ('+type(exc).__name__+')')
    return {'blockers':blockers,'warnings':warnings,'python_dependency_versions':versions,
            'storage':storage,'ready_for_native_validation':not blockers,'installation_authorized':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database',required=True,type=Path)
    p.add_argument('--workspace',required=True,type=Path)
    p.add_argument('--temp',required=True,type=Path)
    p.add_argument('--package-bytes',type=int,default=0)
    a=p.parse_args()
    r=probe(a.database,{'workspace':a.workspace,'temp':a.temp},package_bytes=a.package_bytes)
    print(json.dumps(r,indent=2))
    return 0 if r['ready_for_native_validation'] else 2


if __name__=='__main__':
    raise SystemExit(main())
