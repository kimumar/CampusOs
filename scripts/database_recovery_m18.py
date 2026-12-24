"""M18 read-only source snapshot, isolated migration and SQLite restore rehearsal.

The installed database is opened read-only and never passed to Django migrations.
Migrations run only against a SQLite backup copy. The script proves preservation
of original table rows/primary keys and protected financial records before it
writes a local evidence report. It does not authorize installation.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

PROTECTED_TABLES = frozenset({
    'accounts_studentuser', 'accounts_subscriptionpayment', 'accounts_commercereceiptm01',
    'accounts_studentcommissionm01', 'accounts_studentwithdrawalm01', 'accounts_referralreward',
    'accounts_referralpolicybindingm13', 'accounts_rewardledgerentrym14',
    'accounts_rewardledgerreversalm14', 'accounts_rewardwithdrawalallocationm14',
    'accounts_rewardrecoverym14', 'accounts_campusrevenuebatchm14',
    'accounts_annualprofitshareclosem14', 'cwic_banksettlement',
    'cwic_banksettlementpayment', 'cwic_bankstatementline', 'cwic_journalentry',
    'cwic_journalline', 'cwic_bankmovement055m', 'cwic_paymentreversal055k',
    'cwic_domainevent',
})


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _regular_file(path):
    path = Path(path).absolute()
    st = path.lstat()
    if path.is_symlink() or not path.is_file() or getattr(st, 'st_file_attributes', 0) & 0x400:
        raise ValueError('Database/evidence path must be a regular non-reparse file')
    return path


def _quote(identifier):
    if not isinstance(identifier, str) or not identifier or '"' in identifier or '\x00' in identifier:
        raise ValueError('Unsafe SQLite identifier')
    return '"' + identifier + '"'


def _connect_readonly(path):
    path = Path(path).resolve()
    uri = path.as_uri() + '?mode=ro'
    connection = sqlite3.connect(uri, uri=True, timeout=20)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA query_only=ON')
        connection.execute('BEGIN')
        return connection
    except BaseException:
        connection.close()
        raise


def integrity(path):
    path = _regular_file(path)
    with closing(_connect_readonly(path)) as db:
        quick = [row[0] for row in db.execute('PRAGMA quick_check(1)').fetchall()]
        foreign = db.execute('PRAGMA foreign_key_check').fetchmany(20)
        if quick != ['ok'] or foreign:
            raise ValueError('SQLite integrity or foreign-key check failed')
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        return {'table_count': len(tables), 'quick_check': 'ok', 'foreign_key_violations': 0}


def _table_rows(db, table, projection=None):
    info = db.execute('PRAGMA table_info(' + _quote(table) + ')').fetchall()
    columns = [row['name'] for row in info]
    pk = [row['name'] for row in sorted((r for r in info if r['pk']), key=lambda r: r['pk'])]
    if projection is not None:
        if not set(projection['columns']) <= set(columns) or pk != projection['pk_columns']:
            raise ValueError('Original column or primary-key definition changed: '+table)
        columns = projection['columns']
    select = 'SELECT '+','.join(_quote(x) for x in columns)+' FROM '+_quote(table)
    if pk:
        order = ','.join(_quote(x) for x in pk)
        rows = db.execute(select + ' ORDER BY ' + order).fetchall()
        keys = [tuple(row[name] for name in pk) for row in rows]
    else:
        # No declared key: use complete row values as preservation tokens and
        # separately enforce non-decreasing row count. Avoid unstable rowid
        # assumptions when a migration rebuilds a WITHOUT ROWID table.
        rows = db.execute(select).fetchall()
        keys = [tuple(row[column] for column in columns) for row in rows]
    money = {}
    for column in columns:
        lower = column.lower()
        if lower.endswith('_kobo') or lower.endswith('_ngn') or lower in {'amount', 'amount_minor'}:
            try:
                value = db.execute('SELECT COALESCE(SUM(' + _quote(column) + '),0) FROM ' + _quote(table)).fetchone()[0]
                money[column] = str(value)
            except sqlite3.Error:
                continue
    protected_rows = {}
    if table in PROTECTED_TABLES:
        for key, row in zip(keys, rows):
            body = {column: row[column] for column in columns}
            protected_rows[key] = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':'), default=str).encode()).hexdigest()
    digest = hashlib.sha256(json.dumps(keys, sort_keys=False, separators=(',', ':'), default=str).encode()).hexdigest()
    return {'count': len(rows), 'columns': columns, 'pk_columns': pk, 'keys': set(keys),
            'pk_digest': digest, 'money_sums': money, 'protected_rows': protected_rows}


def inventory(path, projection=None):
    with closing(_connect_readonly(path)) as db:
        names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {name: _table_rows(db, name, projection.get(name) if projection is not None else None) for name in names}


def public_inventory(rows):
    return {name: {'count': row['count'], 'pk_columns': row['pk_columns'],
                   'pk_digest': row['pk_digest'], 'money_sums': row['money_sums'],
                   'protected': name in PROTECTED_TABLES} for name, row in rows.items()}


def compare_preservation(before, after):
    blockers = []
    preserved = 0
    for table, old in before.items():
        new = after.get(table)
        if new is None:
            blockers.append('original_table_missing:' + table)
            continue
        if new['count'] < old['count']:
            blockers.append('row_count_decreased:' + table)
            continue
        if not old['keys'].issubset(new['keys']):
            blockers.append('original_primary_keys_missing:' + table)
            continue
        if table in PROTECTED_TABLES:
            # Existing monetary totals and complete old-row content must remain exact.
            for column, total in old['money_sums'].items():
                if new['money_sums'].get(column) != total:
                    blockers.append('protected_financial_total_changed:' + table + '.' + column)
            for key, digest in old['protected_rows'].items():
                if new['protected_rows'].get(key) != digest:
                    blockers.append('protected_financial_record_changed:' + table)
        preserved += 1
    return {'preserved_original_tables': preserved, 'original_tables': len(before),
            'blockers': sorted(set(blockers)), 'preservation_passed': not blockers}


def sqlite_backup(source, destination):
    source = _regular_file(source)
    destination = Path(destination).absolute()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or destination.is_symlink():
        raise ValueError('Refusing to overwrite an existing recovery snapshot')
    # Reserve the new destination and bound the online backup; source writes
    # are not treated as evidence of a corrupt snapshot.
    fd=os.open(destination,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    deadline=time.monotonic()+120
    def progress(status,remaining,total):
        if time.monotonic()>=deadline:raise TimeoutError('SQLite online backup timed out')
    try:
        with closing(_connect_readonly(source)) as src:
            with closing(sqlite3.connect(destination, timeout=20)) as dst:
                src.backup(dst, pages=256, sleep=0.05,progress=progress)
                dst.commit()
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    try:
        os.chmod(destination, 0o600)
    except OSError:
        pass
    integrity(destination)
    return destination


def _sqlite_database_url(path):
    # dj-database-url accepts sqlite:///C:/... on Windows and sqlite:////... on POSIX.
    raw = Path(path).resolve().as_posix()
    return 'sqlite:///' + quote(raw, safe='/:')


def migrate_frozen(copy_path, backend_root, evidence_dir, python_path=None, timeout=1800):
    backend_root = Path(backend_root).resolve()
    manage = backend_root / 'manage.py'
    if not manage.is_file():
        raise ValueError('Backend manage.py not found')
    copy_path = _regular_file(copy_path)
    before = inventory(copy_path)
    from rehearse_m01_migration import snapshot, approved_price_projection, require_preserved_snapshot
    old_rows=snapshot(copy_path,approved_m09_price=approved_price_projection(backend_root.parent))
    keep={'PATH','SYSTEMROOT','WINDIR','LANG','LC_ALL','TZ','TEMP','TMP','TMPDIR','USERPROFILE','HOME','LOCALAPPDATA','APPDATA'}
    env={k:v for k,v in os.environ.items() if k.upper() in keep}
    env.update(DJANGO_SECRET_KEY='synthetic-cw-rehearsal-only',DJANGO_ALLOWED_HOSTS='localhost,127.0.0.1',EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',CWIC_CANDIDATE_ENABLED='1',CW_TRUST_ENABLED='0',CW_STATE_DIR=str(Path(evidence_dir)/'state'),CW_MEDIA_ROOT=str(Path(evidence_dir)/'media'),CW_STATIC_ROOT=str(Path(evidence_dir)/'static'),PYTHONDONTWRITEBYTECODE='1')
    env['DJANGO_DEBUG'] = '1'
    env['DATABASE_URL'] = _sqlite_database_url(copy_path)
    env['DJANGO_SETTINGS_MODULE'] = 'config.settings'
    env['PYTHONPATH'] = str(backend_root) + os.pathsep + env.get('PYTHONPATH', '')
    executable = python_path or sys.executable
    logs = Path(evidence_dir)
    logs.mkdir(parents=True, exist_ok=True)
    results = []
    for label, args in (('system-check', ['check']), ('migration-drift-check', ['makemigrations', '--check', '--dry-run']),
                        ('migration', ['migrate', '--noinput']), ('post-migration-check', ['check'])):
        command = [executable, '-B', str(manage), *args]
        result = subprocess.run(command, cwd=backend_root, env=env, capture_output=True,
                                 text=True, timeout=timeout, check=False)
        (logs / (label + '.stdout.log')).write_text(result.stdout or '', encoding='utf-8')
        (logs / (label + '.stderr.log')).write_text(result.stderr or '', encoding='utf-8')
        results.append({'step': label, 'returncode': result.returncode,
                        'stdout_sha256': hashlib.sha256((result.stdout or '').encode()).hexdigest(),
                        'stderr_sha256': hashlib.sha256((result.stderr or '').encode()).hexdigest()})
        if result.returncode != 0:
            raise RuntimeError('Frozen database ' + label + ' failed; original database was not modified')
    require_preserved_snapshot(copy_path,old_rows,context='Migration altered original application rows outside approved projection')
    after = inventory(copy_path)
    # Compare existing columns, not newly added defaulted columns. Full
    # restore identity below still covers every new column and table.
    comparison = compare_preservation(before, inventory(copy_path, projection=before))
    if not comparison['preservation_passed']:
        raise RuntimeError('Frozen database migration did not preserve all original records: ' + ','.join(comparison['blockers'][:8]))
    return {'migration_steps': results, 'preservation': {k: v for k, v in comparison.items() if k != 'blockers'},
            'table_inventory_before': public_inventory(before), 'table_inventory_after': public_inventory(after)}


def validate_effective_database_proof(proof_path, target, source_db):
    proof_path = _regular_file(proof_path)
    proof = json.loads(proof_path.read_text(encoding='utf-8-sig'))
    target = Path(target).resolve()
    source_db = Path(source_db).resolve()
    expected = (target / 'backend' / 'local_dev.sqlite3').resolve()
    if source_db != expected:
        raise ValueError('Database path is not the approved R10 local database')
    if (proof.get('schema') != 1 or proof.get('verified') is not True
            or Path(proof.get('target', '')).resolve() != target
            or proof.get('method') != 'windows_restart_manager_and_loopback_readiness'
            or type(proof.get('listener_pid')) is not int or proof['listener_pid'] <= 0
            or type(proof.get('verified_epoch')) not in (int, float)
            or not 0 <= time.time() - proof['verified_epoch'] <= 180):
        raise ValueError('Fresh effective R10 database identity proof required')
    return {'proof_sha256': sha(proof_path), 'listener_pid': proof['listener_pid'],
            'method': proof['method'], 'verified': True,
            'verified_epoch': proof['verified_epoch'], 'verified_at_epoch': time.time()}


def rehearse(source_db, backend_root, evidence_dir, *, run_migrations=True, python_path=None, effective_db_proof=None, target=None):
    source_db = _regular_file(source_db)
    evidence_dir = Path(evidence_dir).absolute()
    evidence_dir.mkdir(parents=True, exist_ok=False)
    effective_proof = validate_effective_database_proof(effective_db_proof, target, source_db) if effective_db_proof else None
    before_integrity = integrity(source_db)
    source_file_sha_before = sha(source_db)
    # Release the source read transaction immediately after the consistent
    # online backup; do not hold a reader across long migrations or tests.
    with closing(_connect_readonly(source_db)) as source_probe:
        source_data_version_before=int(source_probe.execute('PRAGMA data_version').fetchone()[0])
        source_probe.rollback()
        frozen=sqlite_backup(source_db,evidence_dir/'frozen-source.sqlite3')
        source_data_version_after=int(source_probe.execute('PRAGMA data_version').fetchone()[0])
    source_file_sha_after=sha(source_db)
    source_after=integrity(source_db)
    before=inventory(frozen)
    migration={'not_run':True}
    if run_migrations:migration=migrate_frozen(frozen,backend_root,evidence_dir/'migration-logs',python_path=python_path)
    migrated_integrity=integrity(frozen)
    after=inventory(frozen)
    restored=sqlite_backup(frozen,evidence_dir/'restored-rehearsal.sqlite3')
    restored_rows=inventory(restored)
    restored_comparison=compare_preservation(after,restored_rows)
    from sqlite_logical_identity_r18 import require_pre_restart_match
    require_pre_restart_match(frozen,restored)
    if not restored_comparison['preservation_passed'] or public_inventory(after)!=public_inventory(restored_rows):
        raise RuntimeError('SQLite restore rehearsal inventory mismatch')
    # This proves migration on a point-in-time snapshot, not that the active DB
    # was unchanged. The live cutover always freezes and migrates fresh bytes
    # after exclusive maintenance; no rehearsal snapshot is installed.
    report = {
        'schema': 1, 'source_database': str(source_db),
        'source_database_sha256': source_file_sha_before,
        'source_database_sha256_after': source_file_sha_after,
        'source_data_version_before': source_data_version_before,
        'source_data_version_after': source_data_version_after,
        'frozen_snapshot_sha256': sha(frozen), 'restored_snapshot_sha256': sha(restored),
        'source_integrity': before_integrity, 'migrated_integrity': migrated_integrity,
        'snapshot_consistent':True,'source_concurrent_change_observed':source_after!=before_integrity or source_data_version_after!=source_data_version_before or source_file_sha_after!=source_file_sha_before,
        'effective_database_identity': effective_proof,
        'migration': migration, 'restore': {'passed': True,
            'preserved_original_tables': restored_comparison['preserved_original_tables'],
            'original_tables': restored_comparison['original_tables']},
        'live_database_modified': False, 'installation_authorized': False,
        'production_authorized': False,
    }
    report_path = evidence_dir / 'database-recovery-evidence.json'
    with report_path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.flush(); os.fsync(stream.fileno())
    report['evidence_sha256'] = sha(report_path)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-db', required=True, type=Path)
    parser.add_argument('--backend-root', required=True, type=Path)
    parser.add_argument('--evidence-dir', required=True, type=Path)
    parser.add_argument('--python', type=Path)
    parser.add_argument('--effective-db-proof', type=Path)
    parser.add_argument('--target', type=Path)
    parser.add_argument('--no-migrate', action='store_true', help='Snapshot and restore only; does not validate Django migrations.')
    args = parser.parse_args()
    try:
        report = rehearse(args.source_db, args.backend_root, args.evidence_dir,
                          run_migrations=not args.no_migrate, python_path=str(args.python) if args.python else None,
                          effective_db_proof=args.effective_db_proof, target=args.target)
        print(json.dumps(report, indent=2))
        return 0
    except (OSError, sqlite3.Error, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(json.dumps({'passed': False, 'reason': type(exc).__name__ + ': ' + str(exc),
                          'live_database_modified': False, 'installation_authorized': False,
                          'production_authorized': False}, indent=2))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
