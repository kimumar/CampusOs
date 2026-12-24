"""Fail-closed M18 source/native release gate; read-only and never installs or authorizes production."""
import argparse
import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime
from pathlib import Path

# Read-only checks must not create unlisted bytecode inside the candidate.
sys.dont_write_bytecode = True

REQUIRED_SOURCE_MILESTONES = ('m09_m15', 'm16', 'm17', 'm18')
REQUIRED_NATIVE_CHECKS = (
    'django_system_check', 'django_migration_rehearsal', 'django_regression_tests',
    'flutter_analyze', 'flutter_widget_tests', 'windows_install_acceptance',
    'windows_recovery_acceptance', 'postgres_restore_rehearsal',
    'sqlite_database_recovery_rehearsal', 'legacy_reconciliation_preflight',
)


M19_NATIVE_CHECKS=('gitleaks_history_and_package','k6_backend','zap_security','m08_to_candidate_migration')
OWNER_RISK_SCOPE='local_sqlite_owner_risk'
OWNER_RISK_ATTESTATION='I accept the documented incomplete source and deferred security scans for this exact local SQLite installation only; public production is not authorized.'
SCOPES=('full','local_sqlite',OWNER_RISK_SCOPE)
DEFERRED_SCANS=M19_NATIVE_CHECKS[:3]
STANDARD_ATTESTATION='I approve this exact candidate for local installation after reviewing the attached evidence.'


def owner_risk_record(package,scope):
    if scope!=OWNER_RISK_SCOPE:return None
    marker=Path(package)/'handoff/R39_OWNER_LOCAL_RISK_SCOPE.json'
    if not marker.is_file() or json.loads(_regular(marker).read_text(encoding='utf-8')).get('scope')!=OWNER_RISK_SCOPE:
        raise ValueError('Owner-risk local scope not defined by this package')
    source=source_readiness(package)
    return {'scope':scope,'source_complete':source['source_complete'],'source_blockers':source['blockers'],
            'source_status_sha256':source['status_sha256'],'deferred_checks':list(DEFERRED_SCANS),
            'production_authorized':False}


def required_native_checks(package, scope='full'):
    if scope not in SCOPES:raise ValueError('Unknown acceptance scope')
    if scope!='full' and not (Path(package)/'handoff/R18_INTEGRATION_SCOPE.json').is_file():raise ValueError('Local SQLite acceptance not defined by this package')
    checks=REQUIRED_NATIVE_CHECKS if scope=='full' else tuple(c for c in REQUIRED_NATIVE_CHECKS if c!='postgres_restore_rehearsal')
    if scope==OWNER_RISK_SCOPE:
        owner_risk_record(package,scope)
        if not (Path(package)/'backend/accounts/reliability_rules_m19.py').is_file():raise ValueError('Owner-risk scope requires exact M19 package')
        return checks+('m08_to_candidate_migration',)
    return checks+(M19_NATIVE_CHECKS if (Path(package)/'backend/accounts/reliability_rules_m19.py').is_file() else ())

def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _regular(path):
    path = Path(path)
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or getattr(st, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400):
        raise ValueError('Release evidence must be a regular non-reparse file')
    return path


ARTIFACT_GATE_PATH = 'handoff/APPROVED_ARTIFACT_DEFERRAL_R277.json'


def require_reviewed_artifacts(package):
    """R277 separates source closure from acquisition; no risk override.

    A later evidence-bearing candidate must implement and test clearance against
    actual reviewed pins and artifacts. No flag or synthetic receipt clears this
    pending gate in R277. Historical packages retain their original behavior.
    """
    package = Path(package)
    report = package / 'VALIDATION_REPORT.json'
    revision = ''
    if report.exists():
        revision = json.loads(_regular(report).read_text(encoding='utf-8')).get('release_revision', '')
    if (package / ARTIFACT_GATE_PATH).exists() or (isinstance(revision, str) and re.fullmatch(r'R[0-9]+', revision) and int(revision[1:]) >= 277):
        raise ValueError('M46A external artifact certification pending; no installation or owner-risk override')


def source_readiness(package):
    package = Path(package).resolve()
    status_path = _regular(package / 'M16_M17_M18_STATUS.json')
    status = json.loads(status_path.read_text(encoding='utf-8'))
    if status.get('schema') != 1:
        raise ValueError('Unknown M16-M18 status schema')
    milestones = status.get('milestones')
    if not isinstance(milestones, dict):
        raise ValueError('Missing milestone source status')
    blockers = []
    required=REQUIRED_SOURCE_MILESTONES+ (('m19',) if (package/'backend/accounts/reliability_rules_m19.py').is_file() else ())
    for name in required:
        row = milestones.get(name)
        if not isinstance(row, dict) or row.get('source_complete') is not True:
            blockers.append(name)
    # R40 exact milestone inventory supplements, never replaces, the legacy aggregate.
    if 'individual_milestone_closure' in status:
        individual=status['individual_milestone_closure']
        expected={f'm{i:02d}' for i in range(1,20)}
        if not isinstance(individual,dict) or set(individual)!=expected:
            blockers.append('individual_milestone_inventory_invalid')
        else:
            for key,row in individual.items():
                if not isinstance(row,dict) or row.get('source_complete') is not True:
                    blockers.append(key)
    if status.get('source_complete') is not True:
        blockers.append('global_source_closure')
    report_path = package / 'VALIDATION_REPORT.json'
    if report_path.is_file():
        report = json.loads(_regular(report_path).read_text(encoding='utf-8'))
        if report.get('source_complete') is not True:
            blockers.append('validation_report_source_incomplete')
    if (package/'handoff/R75_GROUP_F_MATRIX.md').is_file():
        from group_f_acceptance_r75 import source_blockers
        blockers.extend(source_blockers(package))
    return {
        'source_complete': not blockers,
        'blockers': sorted(set(blockers)),
        'status_sha256': sha(status_path),
        'installation_authorized': False,
        'production_authorized': False,
    }


def validate_native_receipt(package, run, archive_sha256, target, *, scope="full"):
    package = Path(package).resolve()
    run = Path(run).resolve()
    target = Path(target).resolve()
    require_reviewed_artifacts(package)
    source = source_readiness(package)
    risk=owner_risk_record(package,scope)
    if not source['source_complete'] and risk is None:
        raise ValueError('M16-M18 source closure is incomplete: ' + ', '.join(source['blockers']))
    if not re.fullmatch(r'[a-f0-9]{64}', archive_sha256 or ''):
        raise ValueError('Exact archive SHA-256 required')
    if os.name == 'nt':
        local = Path(os.environ.get('LOCALAPPDATA', '')).resolve()
        if run.parent != local or not re.fullmatch(r'CampusWalk-M08-Cutover-[a-f0-9]{32}', run.name):
            raise ValueError('Exact private owner-local cutover directory required')
    receipt_path = _regular(run / 'release-readiness.json')
    receipt = json.loads(receipt_path.read_text(encoding='utf-8-sig'))
    candidate_path = _regular(package / 'CANDIDATE_SOURCE_SHA256.json')
    package_path = _regular(package / 'PACKAGE_CONTENT_SHA256.json')
    if risk is not None:
        if receipt.get('owner_risk')!=risk or receipt.get('production_authorized') is not False:
            raise ValueError('Explicit current owner-risk disclosure required')
    elif receipt.get('owner_risk') is not None:
        raise ValueError('Owner-risk receipt cannot be used for normal acceptance')
    checks = receipt.get('checks')
    required_checks=required_native_checks(package,scope)
    if receipt.get("acceptance_scope","full")!=scope:raise ValueError("Native acceptance scope mismatch")
    if not isinstance(checks, dict) or any(checks.get(name) is not True for name in required_checks) or (risk is not None and set(checks)!=set(required_checks)):
        raise ValueError('All required native acceptance checks must be explicitly true')
    evidence = receipt.get('evidence')
    if not isinstance(evidence, list) or len(evidence) < len(required_checks):
        raise ValueError('Hash-bound native evidence files are required for every check')
    evidence_by_check = {}
    evidence_by_name = {}
    for row in evidence:
        if not isinstance(row, dict):
            raise ValueError('Invalid native evidence row')
        check_name, name, digest = row.get('check'), row.get('name'), row.get('sha256')
        if (check_name not in required_checks or check_name in evidence_by_check or not isinstance(name, str)
                or not name or '/' in name or '\\' in name or ':' in name or name in ('.', '..') or name.casefold() in evidence_by_name
                or not re.fullmatch(r'[a-f0-9]{64}', str(digest or ''))):
            raise ValueError('Unsafe or duplicate native evidence identity')
        path = _regular(run / name)
        if sha(path) != digest:
            raise ValueError('Native evidence fingerprint mismatch')
        if (package/'handoff/R18_INTEGRATION_SCOPE.json').is_file():
            payload=json.loads(path.read_text(encoding='utf-8'))
            if payload.get('check')!=check_name or payload.get('passed') is not True or payload.get('archive_sha256')!=archive_sha256 or Path(payload.get('target','')).resolve()!=target:
                raise ValueError('Native check payload does not match acceptance identity')
            sources=payload.get('sources')
            if not isinstance(sources,list) or not sources:raise ValueError('Missing underlying native artifacts')
            seen=set()
            for item in sources:
                leaf=item.get('path','')
                if not leaf or leaf in ('.','..') or any(c in leaf for c in '/\\:') or leaf.casefold() in seen or sha(_regular(run/leaf))!=item.get('sha256'):
                    raise ValueError('Underlying native artifact changed or unsafe')
                seen.add(leaf.casefold())
        evidence_by_name[name.casefold()] = digest
        evidence_by_check[check_name] = name
    if set(evidence_by_check) != set(required_checks):
        raise ValueError('Every required native check needs its own hash-bound evidence file')
    if (package/'handoff/R18_INTEGRATION_SCOPE.json').is_file() and 'gitleaks_history_and_package' in required_checks:
        from m19_acceptance_r18 import validate
        validate(package,run,archive_sha256)
    if 'm08_to_candidate_migration' in required_checks:
        migration=json.loads(_regular(run/'m08-to-candidate-rehearsal.json').read_text(encoding='utf-8-sig'))
        from incremental_baseline_r56 import migration_plan_path
        expected=json.loads(_regular(migration_plan_path(package)).read_text(encoding='utf-8'))['expected_new_migrations']
        if (migration.get('schema')!=1 or migration.get('migration_plan')!=expected or migration.get('fixture')!='owner_snapshot' or migration.get('forward_migration_passed') is not True or migration.get('rollback_verified') is not True or migration.get('windows_exclusive_handle_exercised') is not True or migration.get('live_database_modified') is not False):
            raise ValueError('Exact native M08 migration and rollback evidence required')
        if (package/'handoff/R20_NATIVE_MIGRATION_CONTRACT.json').is_file() and (migration.get('exact_migration_history_verified') is not True or migration.get('new_migrations')!=len(expected)):
            raise ValueError('R20 exact migration history evidence required')
    if (receipt.get('schema') != 1 or receipt.get('archive_sha256') != archive_sha256
            or receipt.get('candidate_manifest_sha256') != sha(candidate_path)
            or receipt.get('package_manifest_sha256') != sha(package_path)
            or receipt.get('source_status_sha256') != source['status_sha256']
            or Path(receipt.get('target', '')).resolve() != target
            or receipt.get('owner_attestation') != (OWNER_RISK_ATTESTATION if risk is not None else STANDARD_ATTESTATION)
            or not isinstance(receipt.get('attested_by'), str) or not receipt['attested_by'].strip()
            or not isinstance(receipt.get('attested_at'), str)):
        raise ValueError('Native readiness receipt does not bind the exact candidate, target and owner attestation')
    try:
        attested = datetime.fromisoformat(receipt['attested_at'].replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError('Invalid owner attestation timestamp') from exc
    if attested.tzinfo is None:
        raise ValueError('Owner attestation timestamp must include timezone')
    return {'receipt_sha256': sha(receipt_path), 'evidence_count': len(evidence_by_name), 'acceptance_scope':scope,
            'source_status_sha256': source['status_sha256'], 'owner_risk':risk, 'local_installation_authorized': False,
            'production_authorized': False}


def inspect(package,scope="full"):
    package = Path(package).resolve()
    from check_m01_package import check
    require_reviewed_artifacts(package)
    package_result = check(package)
    source = source_readiness(package)
    return {'package': package_result, 'source': source,
            'required_native_checks': list(required_native_checks(package,scope)), 'acceptance_scope':scope, 'owner_risk':owner_risk_record(package,scope),
            'local_installation_authorized': False, 'production_authorized': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', required=True, type=Path)
    parser.add_argument('--source-only', action='store_true')
    parser.add_argument('--scope',choices=SCOPES,default='full')
    parser.add_argument('--run', type=Path)
    parser.add_argument('--archive-sha256')
    parser.add_argument('--target', type=Path)
    args = parser.parse_args()
    try:
        if args.source_only:
            result = inspect(args.package,args.scope)
            if not result['source']['source_complete']:
                print(json.dumps(result, indent=2)); return 2
        else:
            if not all((args.run, args.archive_sha256, args.target)):
                parser.error('--run, --archive-sha256 and --target required without --source-only')
            result = validate_native_receipt(args.package, args.run, args.archive_sha256, args.target,scope=args.scope)
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({'ready': False, 'reason': str(exc), 'local_installation_authorized': False, 'production_authorized': False}, indent=2))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
