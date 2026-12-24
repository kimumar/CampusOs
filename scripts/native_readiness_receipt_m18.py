"""Build hash-bound M18 native readiness evidence from real Windows acceptance outputs.

This creates a local-installation readiness receipt only. It never marks source
closure complete, installs source, changes a database, pauses workers or authorizes
production. The downstream release gate still verifies exact package/source status.
"""
import argparse
import hashlib
import json
import os
import re
import stat
import time
from datetime import datetime, timezone
from pathlib import Path

REQUIRED = (
    'django_system_check', 'django_migration_rehearsal', 'django_regression_tests',
    'flutter_analyze', 'flutter_widget_tests', 'windows_install_acceptance',
    'windows_recovery_acceptance', 'postgres_restore_rehearsal',
    'sqlite_database_recovery_rehearsal', 'legacy_reconciliation_preflight',
)
OWNER_ATTESTATION = 'I approve this exact candidate for local installation after reviewing the attached evidence.'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()


def regular(path):
    path=Path(path).absolute()
    st=path.lstat()
    if path.is_symlink() or not stat.S_ISREG(st.st_mode) or getattr(st,'st_file_attributes',0)&0x400:
        raise ValueError('Evidence must be a regular non-reparse file')
    return path.resolve(strict=True)


def read_json(path):
    return json.loads(regular(path).read_text(encoding='utf-8-sig'))


def read_log(path):
    raw=regular(path).read_bytes()
    encodings=('utf-16','utf-8-sig','utf-8') if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else ('utf-8-sig','utf-8','utf-16')
    for encoding in encodings:
        try:return raw.decode(encoding)
        except UnicodeError:continue
    raise ValueError('Native validation log encoding is not supported')


def block_passed(log, label):
    marker='=== '+label+' ==='
    lines=log.splitlines()
    starts=[i for i,line in enumerate(lines) if line==marker]
    if len(starts)!=1:return False
    start=starts[0]+1
    end=next((i for i in range(start,len(lines)) if lines[i].startswith('=== ')),len(lines))
    block=lines[start:end]
    exits=[line for line in block if line.startswith('EXIT CODE:')]
    return exits==['EXIT CODE: 0'] and not any(line.startswith('VALIDATION FAILED:') for line in block)


def _new_evidence(run, check, source_rows, archive_sha, target):
    name='m18-evidence-'+check+'.json'
    path=Path(run)/name
    payload={'schema':1,'check':check,'passed':True,'archive_sha256':archive_sha,
             'target':str(Path(target).resolve()),'sources':source_rows,
             'created_at':datetime.now(timezone.utc).isoformat(),
             'live_database_modified':False,'installation_authorized':False,
             'production_authorized':False}
    with path.open('x',encoding='utf-8') as stream:
        json.dump(payload,stream,sort_keys=True,indent=2);stream.flush();os.fsync(stream.fileno())
    return {'check':check,'name':name,'sha256':sha(path)}


def build(package, run, archive_sha, target, native_log, validation, database_report,
          legacy_report, postgres_evidence, postgres_backup, effective_db_proof, cutover_db_proof, attested_by, attestation, *, scope="full", m19_evidence=None, migration_report=None):
    package=Path(package).resolve(strict=True);run=Path(run).resolve(strict=True);target=Path(target).resolve(strict=True)
    from release_gate_m18 import required_native_checks, owner_risk_record, OWNER_RISK_ATTESTATION
    checks=required_native_checks(package,scope)
    risk=owner_risk_record(package,scope)
    modern=(package/'handoff/R18_INTEGRATION_SCOPE.json').is_file()
    m19='gitleaks_history_and_package' in checks
    scanner_files=[]
    if m19:
        if not modern or not m19_evidence or not migration_report:
            raise ValueError('M19 native evidence assembler incomplete: exact scanner and migration artifacts required')
        from m19_acceptance_r18 import validate
        scanner_files=validate(package,m19_evidence,archive_sha)
    if 'm08_to_candidate_migration' in checks:
        if not modern or not migration_report:raise ValueError('Exact native migration evidence required')
        migration=read_json(migration_report)
        from incremental_baseline_r56 import migration_plan_path
        expected=read_json(migration_plan_path(package))['expected_new_migrations']
        if (migration.get('schema')!=1 or migration.get('migration_plan')!=expected or migration.get('fixture')!='owner_snapshot' or migration.get('forward_migration_passed') is not True or migration.get('rollback_verified') is not True or migration.get('windows_exclusive_handle_exercised') is not True or migration.get('live_database_modified') is not False):
            raise ValueError('Exact native M08 migration and rollback evidence required')
        if (package/'handoff/R20_NATIVE_MIGRATION_CONTRACT.json').is_file() and (migration.get('exact_migration_history_verified') is not True or migration.get('new_migrations')!=len(expected)):
            raise ValueError('R20 exact migration history evidence required')
    if not re.fullmatch(r'[a-f0-9]{64}',archive_sha or ''):raise ValueError('Exact lowercase archive SHA-256 required')
    if not isinstance(attested_by,str) or not attested_by.strip():raise ValueError('Owner attestation identity required')
    if attestation!=(OWNER_RISK_ATTESTATION if risk is not None else OWNER_ATTESTATION):raise ValueError('Exact owner attestation statement required')
    log=read_log(native_log)
    validation_data=read_json(validation)
    db=read_json(database_report);legacy=read_json(legacy_report)
    postgres=read_json(postgres_evidence) if scope=='full' else None
    postgres_backup=regular(postgres_backup) if scope=='full' else None
    effective_db_proof=regular(effective_db_proof);cutover_db_proof=regular(cutover_db_proof)
    proof_data=read_json(effective_db_proof);cutover_proof=read_json(cutover_db_proof)
    identity=db.get('effective_database_identity',{})
    if (proof_data.get('schema')!=1 or proof_data.get('verified') is not True
            or Path(proof_data.get('target','')).resolve()!=target
            or proof_data.get('method')!='windows_restart_manager_and_loopback_readiness'
            or type(proof_data.get('listener_pid')) is not int or proof_data['listener_pid']<=0
            or type(proof_data.get('verified_epoch')) not in (int,float)
            or type(identity.get('verified_at_epoch')) not in (int,float)
            or not 0 <= identity['verified_at_epoch']-proof_data['verified_epoch'] <= 180):
        raise ValueError('Effective database proof was not fresh at the isolated migration rehearsal')
    if (cutover_proof.get('schema')!=1 or cutover_proof.get('verified') is not True
            or Path(cutover_proof.get('target','')).resolve()!=target
            or cutover_proof.get('method')!='windows_restart_manager_and_loopback_readiness'
            or cutover_proof.get('listener_pid')!=proof_data.get('listener_pid')
            or type(cutover_proof.get('verified_epoch')) not in (int,float)
            or not 0 <= time.time()-cutover_proof['verified_epoch'] <= 180):
        raise ValueError('Fresh pre-cutover database listener proof required')
    if scope=='full' and sha(postgres_backup)!=postgres.get('archive_sha256'):
        raise ValueError('Encrypted PostgreSQL backup hash differs from restore rehearsal evidence')
    if sha(effective_db_proof)!=db.get('effective_database_identity',{}).get('proof_sha256'):
        raise ValueError('Effective database identity proof hash mismatch')
    if (validation_data.get('schema')!=2 or validation_data.get('native_passed') is not True
            or validation_data.get('archive_sha256','').lower()!=archive_sha
            or Path(validation_data.get('target','')).resolve()!=target):
        raise ValueError('Native validation receipt does not match this archive and target')
    apk=regular(validation_data['apk'])
    if sha(apk)!=validation_data.get('apk_sha256') or apk.stat().st_size<1048576:
        raise ValueError('Retained APK evidence failed hash/size verification')
    required_log_blocks={
        'django_system_check':'Django system checks',
        'django_regression_tests':'Complete Django backend test suite',
        'flutter_analyze':'Flutter static analysis',
        'flutter_widget_tests':'Complete Flutter test suite',
        'django_migration_rehearsal':('Disposable M08-to-candidate migration and transactional rollback rehearsal' if modern else 'Disposable forward and reverse M01 database migration rehearsal'),
    }
    for check,label in required_log_blocks.items():
        if not block_passed(log,label):raise ValueError('Native log did not prove successful check: '+label)
    if not block_passed(log,'CWIC and trust integration suites'):
        raise ValueError('CWIC/trust integration regression suite missing or failed')
    if not block_passed(log,'Migration drift check'):
        raise ValueError('Django migration drift check missing or failed')
    if 'VALIDATE ONLY PASSED: no live source change or APK delivery.' not in log or 'PASS: Debug APK built and verified against existing APK.' not in log:
        raise ValueError('Windows validation-only install/build acceptance missing')
    if db.get('schema')!=1 or db.get('installation_authorized') is not False or db.get('live_database_modified') is not False:
        raise ValueError('Database recovery report does not establish isolated non-mutating rehearsal')
    if not modern and (db.get('source_database_sha256')!=db.get('source_database_sha256_after')
            or db.get('source_data_version_before')!=db.get('source_data_version_after')):
        raise ValueError('Installed database changed concurrently during migration/restore rehearsal')
    if modern and db.get('snapshot_consistent') is not True:raise ValueError('Verified point-in-time SQLite snapshot required')
    expected_db=(target/'backend'/'local_dev.sqlite3').resolve()
    if Path(db.get('source_database','')).resolve()!=expected_db:
        raise ValueError('Database rehearsal did not use the exact installed R10 database path')
    identity=db.get('effective_database_identity')
    if not isinstance(identity,dict) or identity.get('verified') is not True or type(identity.get('listener_pid')) is not int or identity['listener_pid']<=0 or not re.fullmatch(r'[a-f0-9]{64}',str(identity.get('proof_sha256',''))):
        raise ValueError('Fresh effective database identity proof missing')
    if db.get('restore',{}).get('passed') is not True:
        raise ValueError('SQLite restore rehearsal did not pass')
    steps=db.get('migration',{}).get('migration_steps',[])
    if not steps or any(row.get('returncode')!=0 for row in steps):
        raise ValueError('Frozen Django migration rehearsal did not pass every step')
    if legacy.get('schema')!=1 or legacy.get('exact_inventory_match') is not True or legacy.get('live_files_changed') is not False or Path(legacy.get('target','')).resolve()!=target:
        raise ValueError('Legacy path/hash preflight is incomplete or changed live files')
    portable=regular(Path(run)/'Portable_Engineering_Tests.txt')
    portable_text=read_log(portable)
    if 'EXIT CODE: 0' not in portable_text or 'M17 RULES EXIT CODE: 0' not in portable_text or 'Ran ' not in portable_text or '\nOK' not in portable_text:
        raise ValueError('Cumulative portable engineering test suite missing or failed')
    if scope=='full':
        if (postgres.get('schema')!=1 or postgres.get('passed') is not True
                or postgres.get('production_authorized') is not False
                or postgres.get('isolated_container') is not True
                or postgres.get('network_disabled') is not True
                or postgres.get('host_mounts') is not False
                or not re.fullmatch(r'postgres@sha256:[a-f0-9]{64}',str(postgres.get('postgres_image','')))):
            raise ValueError('PostgreSQL restore rehearsal evidence is incomplete or not isolated')
        output=regular(Path(postgres_evidence).parent/postgres['output_file'])
        if sha(output)!=postgres.get('output_sha256') or postgres.get('archive_sha256') is None:
            raise ValueError('PostgreSQL restore output hash mismatch')
        output_text=output.read_text(encoding='utf-8',errors='replace')
        if 'All recorded public table counts and sequence states match.' not in output_text:
            raise ValueError('PostgreSQL bundle lacked full table/sequence inventory comparison')

    # Copy supporting evidence into the private cutover directory under fixed leaf names.
    copies=[]
    inputs=[(native_log,'native-validation-output.txt'),(validation,'validation.json'),
            (database_report,'database-recovery-evidence.json'),(legacy_report,'legacy-reconciliation-preflight.json'),
            (portable,'Portable_Engineering_Tests.txt'),(effective_db_proof,'r10-database-preflight.json'),(cutover_db_proof,'r10-database-proof.json')]
    if scope=='full':inputs.extend([(postgres_evidence,'postgres-restore-evidence.json'),(output,'postgres-restore-output.txt')])
    if m19:inputs.extend([(path,path.name) for path in scanner_files])
    if 'm08_to_candidate_migration' in checks:inputs.append((migration_report,'m08-to-candidate-rehearsal.json'))
    for src,dst_name in inputs:
        src=regular(src);dst=run/dst_name
        if dst.exists():
            if sha(dst)!=sha(src):raise ValueError('Existing evidence copy differs: '+dst_name)
        else:
            dst.write_bytes(src.read_bytes())
        copies.append({'path':dst_name,'sha256':sha(dst)})
    # The source rows for each gate bind all relevant artifacts, not just a success flag.
    evidence=[]
    mapping={
        'django_system_check':['native-validation-output.txt'],
        'django_migration_rehearsal':['native-validation-output.txt','database-recovery-evidence.json'],
        'django_regression_tests':['native-validation-output.txt'],
        'flutter_analyze':['native-validation-output.txt'],
        'flutter_widget_tests':['native-validation-output.txt'],
        'windows_install_acceptance':['native-validation-output.txt','validation.json'],
        'windows_recovery_acceptance':['database-recovery-evidence.json','legacy-reconciliation-preflight.json','Portable_Engineering_Tests.txt','postgres-restore-evidence.json','r10-database-preflight.json','r10-database-proof.json'],
        'postgres_restore_rehearsal':['postgres-restore-evidence.json','postgres-restore-output.txt'],
        'sqlite_database_recovery_rehearsal':['database-recovery-evidence.json'],
        'legacy_reconciliation_preflight':['legacy-reconciliation-preflight.json'],
    }
    if m19:
        mapping.update(gitleaks_history_and_package=['m19-scanner-evidence.json','gitleaks_history.txt','gitleaks_package.txt'],k6_backend=['m19-scanner-evidence.json','k6_backend.txt'],zap_security=['m19-scanner-evidence.json','zap_passive.txt','zap_authenticated_active.txt'],m08_to_candidate_migration=['m08-to-candidate-rehearsal.json','native-validation-output.txt'])
    if 'm08_to_candidate_migration' in checks:mapping['m08_to_candidate_migration']=['m08-to-candidate-rehearsal.json','native-validation-output.txt']
    for check in checks:
        source_rows=[row for row in copies if row['path'] in mapping[check]]
        evidence.append(_new_evidence(run,check,source_rows,archive_sha,target))
    receipt={
        'schema':1,'archive_sha256':archive_sha,
        'candidate_manifest_sha256':sha(package/'CANDIDATE_SOURCE_SHA256.json'),
        'package_manifest_sha256':sha(package/'PACKAGE_CONTENT_SHA256.json'),
        'source_status_sha256':sha(package/'M16_M17_M18_STATUS.json'),
        'target':str(target),'acceptance_scope':scope,'checks':{name:True for name in checks},
        'evidence':evidence,'owner_attestation':attestation,'owner_risk':risk,
        'attested_by':attested_by.strip(),'attested_at':datetime.now(timezone.utc).isoformat(),
        'local_installation_authorized':False,'production_authorized':False,
    }
    receipt_path=run/'release-readiness.json'
    if receipt_path.exists():raise ValueError('Release readiness receipt already exists; never overwrite')
    with receipt_path.open('x',encoding='utf-8') as stream:
        json.dump(receipt,stream,sort_keys=True,indent=2);stream.flush();os.fsync(stream.fileno())
    return {'receipt':str(receipt_path),'receipt_sha256':sha(receipt_path),
            'checks':list(checks),'evidence_files':len(evidence),
            'local_installation_authorized':False,'production_authorized':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('package','run','target','native-log','validation','database-report','legacy-report'):
        parser.add_argument('--'+name,required=True,type=Path)
    parser.add_argument('--archive-sha256',required=True)
    parser.add_argument('--postgres-backup',type=Path)
    parser.add_argument('--postgres-evidence',type=Path)
    parser.add_argument('--scope',choices=('full','local_sqlite','local_sqlite_owner_risk'),default='full')
    parser.add_argument('--m19-evidence',type=Path)
    parser.add_argument('--migration-report',type=Path)
    parser.add_argument('--effective-db-proof',required=True,type=Path)
    parser.add_argument('--cutover-db-proof',required=True,type=Path)
    parser.add_argument('--attested-by',required=True)
    parser.add_argument('--attestation',required=True)
    args=parser.parse_args()
    result=build(args.package,args.run,args.archive_sha256.lower(),args.target,args.native_log,
        args.validation,args.database_report,args.legacy_report,args.postgres_evidence,args.postgres_backup,args.effective_db_proof,args.cutover_db_proof,args.attested_by,args.attestation,scope=args.scope,m19_evidence=args.m19_evidence,migration_report=args.migration_report)
    print(json.dumps(result,indent=2));return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(json.dumps({'ready':False,'reason':str(exc),'local_installation_authorized':False,'production_authorized':False},indent=2))
        raise SystemExit(2)
