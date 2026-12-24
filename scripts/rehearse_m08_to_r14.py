"""Isolated M08 -> R14 SQLite rehearsal. No live connection or worker control."""
import argparse, hashlib, json, os, subprocess, sys, tempfile, sqlite3
from contextlib import closing
from urllib.parse import quote
from pathlib import Path
from zipfile import ZipFile
from rehearse_m01_migration import snapshot, sqlite_copy, disposable_transaction_rehearsal, approved_price_projection, require_preserved_snapshot
ROOT=Path(__file__).resolve().parents[1]
H=ROOT/'handoff/history/r12_lineage'
def env_for(db,work):
    keep={'PATH','SYSTEMROOT','WINDIR','LANG','LC_ALL','TZ','TEMP','TMP','TMPDIR','USERPROFILE','HOME','LOCALAPPDATA','APPDATA'}
    env={k:v for k,v in os.environ.items() if k.upper() in keep}
    env.update(DJANGO_SETTINGS_MODULE='config.settings',DJANGO_DEBUG='1',DJANGO_SECRET_KEY='synthetic-migration-fixture-only',DJANGO_ALLOWED_HOSTS='localhost,127.0.0.1',DATABASE_URL='sqlite:///'+quote(db.resolve().as_posix(),safe='/:' ),EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',CWIC_CANDIDATE_ENABLED='1',CW_TRUST_ENABLED='0',CW_STATE_DIR=str(work/'state'),CW_MEDIA_ROOT=str(work/'media'),CW_STATIC_ROOT=str(work/'static'),PYTHONDONTWRITEBYTECODE='1')
    return env

def manage(backend,env,*args):
    subprocess.run([sys.executable,'-B','manage.py',*args],cwd=backend,env=env,check=True,timeout=900,stdout=sys.stderr,stderr=sys.stderr)

def applied_history(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute('SELECT app,name FROM django_migrations').fetchall()
    keys={app+'.'+name for app,name in rows}
    if len(keys)!=len(rows):raise ValueError('Duplicate recorded migrations')
    return keys


def migration_records(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute('SELECT id,app,name,applied FROM django_migrations').fetchall()
    if len({(r[1],r[2]) for r in rows})!=len(rows):raise ValueError('Duplicate migration records')
    return {(r[1],r[2]):(r[0],r[3]) for r in rows}


def require_original_migration_records(before,after):
    if any(after.get(key)!=value for key,value in before.items()):raise ValueError('Original migration record identity changed')
    return True


def require_history_transition(before,after,plan):
    expected=set(plan)
    if len(expected)!=len(plan) or before & expected or after!=before|expected:
        raise ValueError('Migration history does not match the exact approved transition')
    return True


def rehearsal(source=None,target=None,workspace=None):
    if workspace is not None:
        workspace=Path(workspace).resolve(strict=True)
        protected=[ROOT.resolve()]+([Path(target).resolve()] if target else [])
        if any(workspace==x or x in workspace.parents for x in protected):raise ValueError('Rehearsal workspace must be outside live source and package')
    with tempfile.TemporaryDirectory(prefix='cw-m08-r14-',dir=workspace) as tmp:
        work=Path(tmp);db=work/'fixture.sqlite3';old=work/'old';old.mkdir()
        from incremental_baseline_r56 import migration_plan_path, restore_baseline
        incremental=(ROOT/'baseline/R55_INSTALLATION_PIN.json').is_file()
        if incremental:
            restore_baseline(ROOT,old,prefix='backend/')
        else:
            manifest=json.loads((H/'M08_CANDIDATE_SOURCE_SHA256.json').read_text())
            with ZipFile(H/'M08_EXACT_EXTRACTED_REFERENCE.zip') as z:
                for name,expected in manifest.items():
                    if not name.startswith('backend/'):continue
                    rel=Path(name)
                    if rel.is_absolute() or '..' in rel.parts or '\\' in name:raise ValueError('Unsafe source path')
                    data=z.read(name)
                    if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('Historical source hash mismatch')
                    dst=old/rel;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(data)
        env=env_for(db,work)
        if source:sqlite_copy(source,db)
        else:manage(old/'backend',env,'migrate','--noinput','--verbosity','0')
        # An input snapshot must already be at the exact M08 migration graph.
        manage(old/'backend',env,'migrate','--check')
        before_history=applied_history(db)
        before_records=migration_records(db)
        before=snapshot(db,approved_m09_price=approved_price_projection(ROOT))
        original=work/'original.sqlite3';sqlite_copy(db,original)
        plan=json.loads(migration_plan_path(ROOT).read_text())['expected_new_migrations']
        script="import django; django.setup(); from django.db import connection; from pathlib import Path; import sys; assert connection.vendor=='sqlite' and Path(connection.settings_dict['NAME']).resolve()==Path(sys.argv[2]).resolve(); from django.db.migrations.executor import MigrationExecutor; import json,sys; e=MigrationExecutor(connection); e.loader.check_consistent_history(connection); p=e.migration_plan(e.loader.graph.leaf_nodes()); sys.exit(0 if not any(b for m,b in p) and sorted(m.app_label+'.'+m.name for m,b in p)==sorted(json.loads(sys.argv[1])) else 2)"
        subprocess.run([sys.executable,'-B','-c',script,json.dumps(plan),str(db)],cwd=ROOT/'backend',env=env,check=True,timeout=120)
        manage(ROOT/'backend',env,'check')
        manage(ROOT/'backend',env,'makemigrations','--check','--dry-run')
        manage(ROOT/'backend',env,'migrate','--noinput','--verbosity','0')
        manage(ROOT/'backend',env,'migrate','--check')
        manage(ROOT/'backend',env,'check')
        after_history=applied_history(db)
        require_history_transition(before_history,after_history,plan)
        require_original_migration_records(before_records,migration_records(db))
        require_preserved_snapshot(db,before,context='Historical rows or columns changed outside approved projection; migration review required')
        integrated=disposable_transaction_rehearsal(target,ROOT,work,original,db) if target else False
        return {'schema':1,'migration_plan':plan,'exact_migration_history_verified':True,'old_migrations':len(before_history),'new_migrations':len(after_history)-len(before_history),'fixture':'owner_snapshot' if source else ('synthetic_empty_r55' if incremental else 'synthetic_empty_m08'),'old_tables_preserved':len(before),'old_rows_preserved':sum(v['count'] for v in before.values()),'forward_migration_passed':True,'live_database_modified':False,'rollback_verified':integrated,'windows_exclusive_handle_exercised':bool(integrated and os.name=='nt'),'production_authorized':False}
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path);parser.add_argument('--target-root',type=Path);parser.add_argument('--output',type=Path);parser.add_argument('--workspace',type=Path);args=parser.parse_args()
    if args.target_root and (not args.source or args.source.resolve()!=args.target_root.resolve()/'backend/local_dev.sqlite3'):parser.error('Exact target database required')
    result=rehearsal(args.source,args.target_root,args.workspace)
    if args.output:
        from local_install_authority_m08 import write_new
        write_new(args.output,result)
    print(json.dumps(result,indent=2))
