"""Read-only Android APK compatibility check using trusted local Android SDK tools.
Never installs an APK. Exact single-signer comparison is deliberately conservative.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

APP_ID = 'com.example.campusos_mobile'
MAX_VERSION = 2100000000
# Reviewed merged-APK additions, scoped to local debug upgrades only.
# Billing review: 056.12A Student Visual Polish native report (2026-12-07),
# pinned in_app_purchase / in_app_purchase_android and PlayBillingM01.
# Permission is required by Google Play; it does not authorize purchases.
# https://support.google.com/googleplay/android-developer/answer/1153481
REVIEWED_LOCAL_PERMISSIONS = {
    'android.permission.USE_BIOMETRIC': 'Native biometric authentication',
    'android.permission.USE_FINGERPRINT': 'Legacy fingerprint compatibility',
    'android.permission.WAKE_LOCK': 'Background message delivery / processing',
    'com.google.android.c2dm.permission.RECEIVE': 'Firebase messaging delivery',
    'com.android.vending.BILLING': 'Google Play subscription billing (local debug review only)',
}


def parse(badging, signing):
    packages = re.findall(r"^package: name='([A-Za-z0-9_.]+)' versionCode='([0-9]+)'", badging, re.M)
    certs = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})\s*$', signing, re.M)
    if len(packages) != 1 or len(certs) != 1:
        raise ValueError('Unrecognized APK metadata or unsupported multiple/rotated signers')
    name, version = packages[0]
    version = int(version)
    if not 1 <= version <= MAX_VERSION:
        raise ValueError('Invalid Android version code')
    permissions = sorted(set(re.findall(r"^uses-permission(?:-sdk-23)?: name='([^']+)'", badging, re.M)))
    return {'application_id': name, 'version_code': version, 'signer_sha256': certs[0].lower(),
            'debuggable': bool(re.search(r'^application-debuggable\b', badging, re.M)),
            'permissions': permissions}


def compare(reference, candidate, mode, reviewed_local_permissions=False):
    blockers = []
    if reference['application_id'] != APP_ID or candidate['application_id'] != reference['application_id']:
        blockers.append('Application ID mismatch')
    if reference['signer_sha256'] != candidate['signer_sha256']:
        blockers.append('Signing certificate mismatch; never uninstall to bypass')
    if candidate['version_code'] <= reference['version_code']:
        blockers.append('Version code must increase')
    if mode == 'release' and candidate['debuggable']:
        blockers.append('Debuggable production candidate')
    if mode == 'debug' and not candidate['debuggable']:
        blockers.append('Expected explicitly debuggable LAN test candidate')
    new_permissions = sorted(set(candidate['permissions']) - set(reference['permissions']))
    approved = (sorted(set(new_permissions) & REVIEWED_LOCAL_PERMISSIONS.keys())
                if reviewed_local_permissions and mode == 'debug'
                and reference['debuggable'] and candidate['debuggable'] else [])
    unreviewed = sorted(set(new_permissions) - set(approved))
    if unreviewed:
        blockers.append('New permissions require independent review')
    return {'compatible_under_checked_rules': not blockers, 'blockers': blockers,
            'new_permissions': new_permissions, 'reviewed_local_permissions': approved,
            'unreviewed_permissions': unreviewed, 'production_authorized': False}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def run(argv):
    result = subprocess.run([str(x) for x in argv], capture_output=True, text=True,
                            encoding='utf-8', errors='replace', timeout=120, check=False)
    if result.returncode:
        raise ValueError('Android SDK metadata/signature verification failed')
    return result.stdout


def inspect(apk, build_tools, java):
    apk = apk.resolve(strict=True)
    if apk.suffix.lower() != '.apk' or not apk.is_file():
        raise ValueError('Expected APK file')
    aapt = build_tools / ('aapt.exe' if __import__('os').name == 'nt' else 'aapt')
    signer = build_tools / 'lib/apksigner.jar'
    if not aapt.is_file() or not signer.is_file():
        raise ValueError('Trusted Android build-tools must contain aapt and lib/apksigner.jar')
    before = digest(apk)
    result = parse(run([aapt, 'dump', 'badging', apk]),
                   run([java, '-jar', signer, 'verify', '--print-certs', apk]))
    if digest(apk) != before:
        raise ValueError('APK changed during inspection')
    result['apk_sha256'] = before
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    refs=p.add_mutually_exclusive_group(required=True)
    refs.add_argument('--reference', type=Path)
    refs.add_argument('--reference-evidence', type=Path)
    p.add_argument('--candidate', type=Path)
    p.add_argument('--build-tools', type=Path, required=True)
    p.add_argument('--java', default='java')
    p.add_argument('--mode', choices=('debug', 'release'), default='release')
    p.add_argument('--reviewed-local-permissions', action='store_true',
                   help='Permit only explicitly reviewed permissions in local debug upgrades')
    args = p.parse_args()
    try:
        if args.reference_evidence:
            if args.mode!='debug':raise ValueError('Lost APK evidence is local debug only')
            from apk_reference_recovery_r53 import reference_from_log
            reference=reference_from_log(args.reference_evidence)
        else:
            reference = inspect(args.reference, args.build_tools.resolve(strict=True), args.java)
        if reference['application_id'] != APP_ID:
            raise ValueError('Reference does not match existing Campus Walk application ID')
        report = {'reference': reference, 'production_authorized': False}
        if args.candidate:
            candidate = inspect(args.candidate, args.build_tools.resolve(strict=True), args.java)
            report.update(candidate=candidate, **compare(reference, candidate, args.mode, args.reviewed_local_permissions))
        print(json.dumps(report, indent=2))
        return 2 if report.get('blockers') else 0
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({'error': str(exc), 'production_authorized': False}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
