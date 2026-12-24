"""Rehearse M01 forward and reverse migrations on a disposable SQLite copy.
Never modifies the source database, starts a server, calls billing, or restores
live data. Reports counts and checks only; no student records or secrets.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import quote as url_quote

EXPECTED = [('accounts','0017_m01_commercial'),('accounts','0018_m01_checkout_resolution'),('accounts','0019_m01_unified_commerce'),('accounts','0020_m01_student_withdrawal'),('accounts','0021_m01_payout_destination'),('accounts','0022_m01_google_notification'),('accounts','0023_m01_paystack_live_invoice'),('accounts','0024_m01_google_live_order'),('accounts','0025_m01_provider_recovery'),('accounts','0026_m01_recovery_cases'),('accounts','0027_m01_settlement_recovery'),('accounts','0028_m01_unmatched_google'),('accounts','0029_m02_institutional_questions'),('accounts','0030_m03_server_growth'),('accounts','0031_m03_growth_campaigns'),('accounts','0032_m05_sponsorship')]
BASE = ('accounts','0016_renewal_attempt056')

def quote(name):
    return '"'+name.replace('"','""')+'"'

def sqlite_copy(source,dest, *, timeout_seconds=120):
    from verify_target05612 import _unsafe
    source=Path(source).absolute();dest=Path(dest).absolute()
    if not source.is_file() or _unsafe(source.lstat()) or source.suffix.lower() not in {'.db','.sqlite','.sqlite3'} or dest.exists() or dest.is_symlink():
        raise ValueError('Expected regular SQLite source and a new snapshot destination')
    if not dest.parent.is_dir() or not 0 < timeout_seconds <= 900:
        raise ValueError('Invalid snapshot destination or timeout')
    # Reserve destination exclusively before opening it through SQLite.
    fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    deadline=time.monotonic()+timeout_seconds
    def progress(status,remaining,total):
        if time.monotonic()>=deadline:raise TimeoutError('SQLite snapshot timed out')
    try:
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,timeout=min(5,timeout_seconds))) as src, closing(sqlite3.connect(dest,timeout=min(5,timeout_seconds))) as dst:
            src.backup(dst,pages=256,sleep=.05,progress=progress)
            integrity(dst)
    except BaseException:
        # Only remove the destination reserved above; the source is untouched.
        dest.unlink(missing_ok=True)
        raise


def integrity(db):
    if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
        raise ValueError('SQLite integrity failed')
    if db.execute('PRAGMA foreign_key_check').fetchone() is not None:
        raise ValueError('SQLite foreign key integrity failed')


def snapshot(path, prior=None, *, allow_added=False, approved_m09_price=False):
    """Hash each existing table's old columns; compare multisets of old rows."""
    result={}
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        integrity(db)
        tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        # Migration and post_migrate system bookkeeping can legitimately change;
        # verify migration graph separately. All student and ledger data included.
        tables=[t for t in tables if t not in ('django_migrations','django_content_type','auth_permission')]
        if prior is not None and (not set(prior)<=set(tables) or (not allow_added and set(tables)!=set(prior))):
            raise ValueError('Existing application table inventory changed')
        for table in (list(prior) if prior is not None else tables):
            info=list(db.execute('PRAGMA table_info('+quote(table)+')'))
            columns=[r[1] for r in info]
            pk=[r[1] for r in sorted((r for r in info if r[5]),key=lambda r:r[5])]
            old=prior[table]['columns'] if prior is not None else columns
            if not set(old)<=set(columns) or (prior is not None and pk!=prior[table]['pk_columns']):raise ValueError('Existing application column or primary key changed')
            rows=db.execute('SELECT '+','.join(map(quote,old))+' FROM '+quote(table))
            # No data leaves this temporary process; hash a sorted multiset so
            # SQLite table rebuilds and row order cannot mask changes.
            def expected_row(r):
                if not approved_m09_price or table!='accounts_campusbusinesssettings':return tuple(r)
                values=list(r)
                if values[old.index('id')]!=1:return tuple(values)
                monthly=old.index('monthly_price_ngn');intro=old.index('monthly_intro_price_ngn')
                if values[intro]!=300 or values[monthly] not in (1000,700):raise ValueError('Unexpected prior business price; owner review required')
                values[monthly]=700
                return tuple(values)
            hashes=sorted(hashlib.sha256(repr(expected_row(r)).encode('utf-8')).digest() for r in rows)
            result[table]={'columns':old,'pk_columns':pk,'count':len(hashes),'digest':hashlib.sha256(b''.join(hashes)).hexdigest()}
    return result


def approved_price_projection(package):
    """Only the existing, exact R30 approved singleton price transition."""
    if (Path(package)/'baseline/R55_INSTALLATION_PIN.json').is_file():
        from incremental_baseline_r56 import migration_plan_path
        migration_plan_path(package)
        return False
    plan=Path(package)/'handoff/R30_MIGRATION_PLAN.json'
    if not plan.is_file():return False
    data=json.loads(plan.read_text(encoding='utf-8'))
    if (data.get('approved_mutable_projection') != 'accounts_campusbusinesssettings.pk=1 monthly_price_ngn 1000 -> 700; all other columns and rows unchanged'
            or 'accounts.0049_m09_approved_monthly_700' not in data.get('expected_new_migrations', [])):
        raise ValueError('Invalid approved price migration contract')
    return True


def require_preserved_snapshot(path, expected, *, context):
    actual=snapshot(path,expected,allow_added=True)
    if actual!=expected:
        changed=sorted(t for t in expected if actual.get(t)!=expected[t])
        raise RuntimeError(context+': '+', '.join(changed[:20]))
    return actual


def configure(copy,work):
    # Start from a minimal OS environment; never import production settings or
    # inherit provider, mail, Trust, database, or other credential variables.
    keep={'PATH','SYSTEMROOT','WINDIR','LANG','LC_ALL','TZ','TEMP','TMP','TMPDIR','USERPROFILE','HOME','LOCALAPPDATA','APPDATA'}
    minimal={k:v for k,v in os.environ.items() if k.upper() in keep}
    os.environ.clear();os.environ.update(minimal)
    os.environ.update(DJANGO_SETTINGS_MODULE='config.settings',DJANGO_DEBUG='1',DJANGO_SECRET_KEY='synthetic-m01-migration-rehearsal-only-key',DJANGO_ALLOWED_HOSTS='localhost,127.0.0.1',DATABASE_URL='sqlite:///'+url_quote(copy.resolve().as_posix(),safe='/:' ),EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',CWIC_CANDIDATE_ENABLED='1',CW_TRUST_ENABLED='0',CW_STATE_DIR=str(work/'state'),CW_MEDIA_ROOT=str(work/'media'),CW_STATIC_ROOT=str(work/'static'))
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))


def disposable_transaction_rehearsal(target_root, package_root, work, original, migrated):
    # Never pass the live target to the write-capable transaction engine.
    from m01_install_transaction import OfflineTransaction, sha, verify_exact, safe_path
    from shutil import copyfile
    package_root=Path(package_root).resolve();target_root=Path(target_root).resolve()
    base=json.loads((package_root/'BASELINE_SOURCE_SHA256.json').read_text(encoding='utf-8'))
    if (package_root/'baseline/R55_INSTALLATION_PIN.json').is_file():
        from incremental_baseline_r56 import active_candidate_manifest
        candidate=active_candidate_manifest(package_root)
    else:
        candidate=json.loads((package_root/'CANDIDATE_SOURCE_SHA256.json').read_text(encoding='utf-8'))
    verify_exact(target_root,base);verify_exact(package_root,candidate)
    clone=work/'transaction-clone';clone.mkdir()
    for name in base:
        src=safe_path(target_root,name);dst=safe_path(clone,name);dst.parent.mkdir(parents=True,exist_ok=True);copyfile(src,dst)
    db=clone/'transaction.sqlite3';copyfile(original,db);old=sha(db)
    guard=lambda: clone.parent==work and clone!=target_root and not clone.is_symlink()
    # Windows validation exercises the actual no-share handle on the disposable clone.
    # On other OSes retain the existing isolated fixture behavior; no Windows claim.
    from contextlib import nullcontext
    from exclusive_sqlite_m08 import windows_exclusive_database
    with (windows_exclusive_database(db) if os.name=='nt' else nullcontext(None)) as locked:
        digest=lambda:locked.digest() if locked is not None else sha(db)
        failed=OfflineTransaction(clone,package_root,work/'rollback-fixture','transaction.sqlite3',base,candidate,guard,locked_db=locked)
        failed.prepare(migrated)
        try:failed.commit(lambda:False)
        except RuntimeError:
            if failed.load()['phase']!='rolled_back' or digest()!=old:raise RuntimeError('Disposable rollback not verified')
        else:raise RuntimeError('Forced failure did not trigger rollback')
        passed=OfflineTransaction(clone,package_root,work/'commit-fixture','transaction.sqlite3',base,candidate,guard,locked_db=locked)
        passed.prepare(migrated);passed.commit(lambda:True)
        if passed.load()['phase']!='committed' or digest()!=sha(migrated):raise RuntimeError('Disposable integration not verified')
    return True


def rehearse(source,target_root=None):
    with tempfile.TemporaryDirectory(prefix='CampusWalk-M01-rehearsal-') as tmp:
        work=Path(tmp);copy=work/'copy.sqlite3'
        sqlite_copy(source,copy)
        before=snapshot(copy)
        original=work/'original.sqlite3'
        sqlite_copy(copy,original)
        configure(copy,work)
        import django
        django.setup()
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        from django.core.management import call_command
        if connection.vendor!='sqlite' or Path(connection.settings_dict['NAME']).resolve()!=copy.resolve():
            raise RuntimeError('Migration target is not the disposable snapshot')
        executor=MigrationExecutor(connection)
        executor.loader.check_consistent_history(connection)
        plan=executor.migration_plan(executor.loader.graph.leaf_nodes())
        if [(m.app_label,m.name) for m,b in plan]!=EXPECTED or any(b for m,b in plan):
            raise RuntimeError('Expected exactly the expected forward M01 migrations; source schema drift requires review')
        call_command('migrate',interactive=False,verbosity=0)
        connection.close()
        if snapshot(copy,before,allow_added=True)!=before:raise RuntimeError('Existing application data changed during forward migration')
        executor=MigrationExecutor(connection)
        if executor.migration_plan(executor.loader.graph.leaf_nodes()):raise RuntimeError('Forward migrations incomplete')
        connection.close()
        integrated=disposable_transaction_rehearsal(target_root,Path(__file__).resolve().parents[1],work,original,copy) if target_root else False
        executor=MigrationExecutor(connection)
        plan=executor.migration_plan([BASE])
        if [(m.app_label,m.name) for m,b in plan]!=list(reversed(EXPECTED)) or not all(b for m,b in plan):
            raise RuntimeError('Unexpected reverse migration plan')
        call_command('migrate',*BASE,interactive=False,verbosity=0)
        connection.close()
        if snapshot(copy,before)!=before:raise RuntimeError('Existing application data changed during reverse migration')
        return {'forward_and_reverse_passed':True,'disposable_integration_passed':integrated,'windows_exclusive_handle_exercised':bool(integrated and os.name=='nt'),'old_tables_preserved':len(before),'old_rows_preserved':sum(r['count'] for r in before.values()),'migrations':EXPECTED,'live_database_modified':False,'installation_authorized':False}


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--source',required=True,type=Path);ap.add_argument('--target-root',type=Path);args=ap.parse_args()
    try:report=rehearse(args.source,args.target_root)
    except Exception as exc:
        # Avoid printing exception data containing local records or credentials.
        print(json.dumps({'forward_and_reverse_passed':False,'error_type':type(exc).__name__,'installation_authorized':False}));return 2
    print(json.dumps(report));return 0

if __name__=='__main__':raise SystemExit(main())
