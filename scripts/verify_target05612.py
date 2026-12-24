"""Read-only expected-source verifier. No live collection, repair, or installer.

The caller must separately verify package authenticity and addition collisions,
and use strict installed inventory mode under its maintenance guard.
"""
import argparse
import hashlib
import json
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path

SHA = re.compile(r'[0-9a-f]{64}\Z')
PART = re.compile(r'[^\\/:*?"<>|\x00-\x1f]+\Z')
RESERVED = re.compile(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?\Z', re.I)


def validate_manifest(manifest):
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError('Expected a nonempty source manifest')
    seen = set()
    for name, digest in manifest.items():
        if not isinstance(name, str) or any(not PART.fullmatch(p) or p in ('.', '..') or p.endswith(('.', ' ')) or RESERVED.fullmatch(p) for p in name.split('/')):
            raise ValueError('Unsafe manifest path: ' + repr(name))
        if name.casefold() in seen:
            raise ValueError('Case-insensitive path collision: ' + name)
        seen.add(name.casefold())
        if not isinstance(digest, str) or not SHA.fullmatch(digest):
            raise ValueError('Invalid SHA-256 for ' + name)
    return manifest


def _no_duplicate_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def read_manifest(path):
    return validate_manifest(json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=_no_duplicate_pairs))


def _unsafe(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))


def _regular_path(root, name):
    path = root
    parts = name.split('/')
    for i, part in enumerate(parts):
        path = path / part
        info = path.lstat()
        if _unsafe(info) or (i < len(parts)-1 and not stat.S_ISDIR(info.st_mode)) or (i == len(parts)-1 and not stat.S_ISREG(info.st_mode)):
            raise ValueError('Unsafe path component or file type')
    return path


@contextmanager
def _windows_read_locked(path):
    """Read via a Win32 handle that denies concurrent writes/deletes and does not follow a final reparse point."""
    import ctypes
    import msvcrt
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT.
    handle = create(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
    if handle == ctypes.c_void_p(-1).value or handle is None:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        close(handle)
        raise
    try:
        file = os.fdopen(fd, 'rb')
    except BaseException:
        os.close(fd)
        raise
    with file:
        yield file


def _windows_signature(file):
    """Use the SAME native handle metadata API for both opens, not lstat vs fstat."""
    import ctypes
    import msvcrt
    from ctypes import wintypes
    class FileInfo(ctypes.Structure):
        _fields_ = [('attributes', wintypes.DWORD), ('created', wintypes.FILETIME),
                    ('accessed', wintypes.FILETIME), ('written', wintypes.FILETIME),
                    ('volume', wintypes.DWORD), ('size_high', wintypes.DWORD),
                    ('size_low', wintypes.DWORD), ('links', wintypes.DWORD),
                    ('index_high', wintypes.DWORD), ('index_low', wintypes.DWORD)]
    get = ctypes.WinDLL('kernel32', use_last_error=True).GetFileInformationByHandle
    get.argtypes = (wintypes.HANDLE, ctypes.POINTER(FileInfo))
    get.restype = wintypes.BOOL
    info = FileInfo()
    if not get(msvcrt.get_osfhandle(file.fileno()), ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    if info.attributes & (0x400 | 0x10):
        raise ValueError('Unsafe Windows reparse point or directory handle')
    if not (info.index_high or info.index_low):
        raise ValueError('Windows filesystem did not provide a verifiable file identity')
    return (info.volume, info.index_high, info.index_low, info.size_high, info.size_low,
            info.written.dwHighDateTime, info.written.dwLowDateTime,
            info.created.dwHighDateTime, info.created.dwLowDateTime)


def _posix_signature(file):
    st = os.fstat(file.fileno())
    if _unsafe(st) or not stat.S_ISREG(st.st_mode):
        raise ValueError('Unsafe file handle')
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


@contextmanager
def _posix_read(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as file:
        yield file


def _stable_digest(root, name, *, opener=None, signature=None):
    # Comparing Windows lstat with fstat is unreliable: Python/Windows can report
    # different inode/device/creation metadata for the same unchanged file.
    # Compare handle to handle; hold the first Windows read-only sharing lock
    # until a second no-reparse handle confirms the current path identity.
    opener = opener or (_windows_read_locked if os.name == 'nt' else _posix_read)
    signature = signature or (_windows_signature if os.name == 'nt' else _posix_signature)
    path = _regular_path(root, name)
    with opener(path) as file:
        before = signature(file)
        digest = hashlib.sha256()
        for chunk in iter(lambda: file.read(1024*1024), b''):
            digest.update(chunk)
        after = signature(file)
        with opener(_regular_path(root, name)) as current:
            if before != after or after != signature(current):
                raise ValueError('File changed during verification')
        _regular_path(root, name)
    return digest.hexdigest()


# Exact logged runtime outputs, not a blanket extension or gitignore exemption.
LOG_FILE = re.compile(r'logs/(?:campuswalk_(?:autopilot|daily|weekly)_\d{8}_\d{6}_\d{6}|gigs_(?:daily|weekly)_\d{8}_\d{6})\.log\Z')


def read_validation_policy(manifest_path):
    policy = json.loads(Path(__file__).with_name('reviewed_legacy_inventory05612.json').read_text(encoding='utf-8'), object_pairs_hook=_no_duplicate_pairs)
    if policy.get('version') != 1:
        raise ValueError('Unknown validation inventory policy')
    candidate = read_manifest(Path(manifest_path).with_name('CANDIDATE_SOURCE_SHA256.json'))
    base = read_manifest(manifest_path)
    # R17 uses the fully completed M08 baseline, not the pre-M08 legacy collector.
    # No legacy exceptions are allowed on this exact installed baseline.
    if (Path(manifest_path).parent/'baseline/R55_INSTALLATION_PIN.json').is_file():
        from incremental_baseline_r56 import baseline
        baseline(Path(manifest_path).parent)
        return {'version':1,'historical_addition_hashes':{},'reviewed_legacy_paths':{},'observed_local_addition_hashes_validation_only':{}},candidate
    reference=Path(manifest_path).parent/'handoff/history/r12_lineage/M08_CANDIDATE_SOURCE_SHA256.json'
    if reference.is_file() and Path(manifest_path).read_bytes()==reference.read_bytes():
        return {'version':1,'historical_addition_hashes':{},'reviewed_legacy_paths':{},'observed_local_addition_hashes_validation_only':{}},candidate
    for key in ('historical_addition_hashes', 'reviewed_legacy_paths'):
        for name, hashes in policy[key].items():
            validate_manifest({name: '0'*64})
            if name in base or not isinstance(hashes, list) or any(not isinstance(h,str) or not SHA.fullmatch(h) for h in hashes):
                raise ValueError('Invalid legacy inventory policy entry')
            if (name in candidate) != (key == 'historical_addition_hashes') or (key == 'historical_addition_hashes' and not hashes):
                raise ValueError('Legacy inventory policy conflicts with manifest ownership')
    # Observed local bytes are NOT trusted historical source. Only these two
    # deployment-only paths can be recorded for isolated validation; no use
    # of their local content and no live-cutover authorization is granted.
    observed = policy.get('observed_local_addition_hashes_validation_only', {})
    if not isinstance(observed, dict):
        raise ValueError('Invalid observed local additions policy')
    for name, digest in observed.items():
        if (name not in {'deploy048/.env.production.example', 'deploy048/deploy.sh'}
                or name not in policy['historical_addition_hashes']
                or not isinstance(digest, str) or not SHA.fullmatch(digest)):
            raise ValueError('Invalid observed local addition')
    return policy, candidate


# Installed source verification is deliberately separate from archive metadata verification.
# Only named generated/runtime directories are excluded; unknown files are reported, never removed.
RUNTIME_DIRS = {'.git', '.venv', 'venv', '.idea', '.vscode', 'backend/.venv',
                'backend/venv', 'backend/media', 'backend/staticfiles', 'backend/backups',
                'mobile/.dart_tool', 'mobile/build', 'mobile/.gradle', 'mobile/android/.gradle',
                'mobile/android/app/build', 'mobile/ios/Pods', 'mobile/ios/.symlinks',
                'mobile/windows/flutter/ephemeral', 'mobile/linux/flutter/ephemeral',
                'mobile/macos/Flutter/ephemeral', 'mobile/ios/Flutter/ephemeral',
                'mobile/macos/Pods', 'mobile/macos/.symlinks',
                'mobile/ios/Flutter/flutter_assets', 'mobile/ios/Flutter/App.framework',
                'mobile/ios/Flutter/Flutter.framework',
                'mobile/android/.cxx', 'mobile/android/app/.cxx', 'mobile/android/build',
                'mobile/android/captures', 'mobile/android/app/debug',
                'mobile/android/app/profile', 'mobile/android/app/release',
                'mobile/.pub-cache', 'mobile/.pub', 'mobile/coverage',
                'mobile/.widget_preview', 'mobile/.build',
                'mobile/ios/Runner.xcodeproj/xcuserdata',
                'mobile/ios/Runner.xcodeproj/project.xcworkspace/xcuserdata',
                'mobile/ios/Runner.xcworkspace/xcuserdata',
                'mobile/macos/Runner.xcodeproj/xcuserdata',
                'mobile/macos/Runner.xcodeproj/project.xcworkspace/xcuserdata',
                'mobile/macos/Runner.xcworkspace/xcuserdata', 'mobile/.idea',
                '.campusos_backups', '.campuswalk_backups',
                'CampusOS_M02_Backup_20261108-065050', 'cw028_backup_20261123_110416',
                'cw030_backup_20261123_122438', 'cw031_backup_20261123_122745',
                'm04b1_backup_20261109_170622'}
RUNTIME_FILES = {'.env', 'backend/.env', 'backend/local_dev.sqlite3',
                 'backend/local_dev.sqlite3-wal', 'backend/local_dev.sqlite3-shm',
                 'backend/local_dev.sqlite3-journal', 'backend/.gigs035.worker.lock', 'deploy048/.env.production',
                 'mobile/android/local.properties', 'mobile/android/key.properties',
                 'mobile/android/app/google-services.json', 'mobile/ios/Runner/GoogleService-Info.plist',
                 'mobile/.flutter-plugins-dependencies', 'mobile/.flutter-plugins',
                 'mobile/.packages', 'mobile/ios/Flutter/Generated.xcconfig',
                 'mobile/ios/Flutter/flutter_export_environment.sh',
                 'mobile/ios/Flutter/.last_build_id', 'mobile/ios/Flutter/Flutter.podspec',
                 'mobile/ios/Flutter/app.flx', 'mobile/ios/Flutter/app.zip'}

def unexpected_inventory(root, manifest, runtime_files=(), *, excluded_dirs=None, validation_policy=None, legacy_records=None):
    expected = set(manifest)
    # Case-fold ownership checks so Windows case aliases cannot hide source.
    # Precompute manifest-owned directory prefixes instead of repeatedly scanning all paths.
    owned_dirs = set()
    for name in expected:
        parts = name.casefold().split('/')
        owned_dirs.update('/'.join(parts[:i]) for i in range(1, len(parts)))
    allowed = RUNTIME_FILES | set(runtime_files)
    findings = []

    def walk_error(exc):
        # os.walk normally silently ignores unreadable directories. Fail closed instead.
        try:
            rel = Path(exc.filename).relative_to(root).as_posix()
        except (TypeError, ValueError):
            rel = '.'
        findings.append({'path': rel, 'reason': 'inventory_scan_failed'})

    for directory, dirs, files in os.walk(root, followlinks=False, onerror=walk_error):
        for name in list(dirs):
            p = Path(directory)/name; rel = p.relative_to(root).as_posix()
            try:
                st = p.lstat()
                if _unsafe(st) or not stat.S_ISDIR(st.st_mode):
                    findings.append({'path':rel,'reason':'unsafe_inventory_link'}); dirs.remove(name)
                elif rel in RUNTIME_DIRS or name == '__pycache__':
                    # Never hide manifest-owned source under an exclusion. Never follow a linked root.
                    if rel.casefold() not in owned_dirs:
                        dirs.remove(name)
                        if excluded_dirs is not None: excluded_dirs.append(rel)
            except OSError:
                findings.append({'path':rel,'reason':'inventory_scan_failed'}); dirs.remove(name)
        for name in files:
            p = Path(directory)/name; rel = p.relative_to(root).as_posix()
            if rel in expected: continue
            try:
                st=p.lstat()
                if _unsafe(st) or not stat.S_ISREG(st.st_mode):
                    findings.append({'path':rel,'reason':'unsafe_inventory_file'})
                elif rel == 'backend/local_dev.sqlite3.cw_autopilot_m07.lock':
                    # Autopilot's persistent OS lock is one byte (or empty during creation).
                    # Never ignore arbitrary .lock files or unsafe links.
                    if st.st_size not in (0, 1):
                        findings.append({'path':rel,'reason':'invalid_autopilot_runtime_lock'})
                elif rel in allowed or LOG_FILE.fullmatch(rel):
                    pass
                elif validation_policy and rel in validation_policy[0]['historical_addition_hashes']:
                    policy, candidate = validation_policy
                    actual = _stable_digest(root, rel)
                    hashes = policy['historical_addition_hashes'][rel]
                    observed = policy.get('observed_local_addition_hashes_validation_only', {}).get(rel)
                    if actual in hashes or actual == candidate[rel]:
                        if legacy_records is not None:
                            legacy_records.append({'path':rel,'reason':'verified_existing_candidate_addition_validation_only','actual':actual,'live_reconciliation_required':True})
                    elif rel in {'deploy048/.env.production.example', 'deploy048/deploy.sh'} and actual == observed:
                        if legacy_records is not None:
                            legacy_records.append({'path':rel,'reason':'observed_local_conflict_isolated_validation_only','actual':actual,'historical_sha256':hashes,'candidate_sha256':candidate[rel],'content_reviewed':False,'live_reconciliation_required':True})
                    else:
                        findings.append({'path':rel,'reason':'legacy_addition_hash_conflict','actual':actual,'historical_sha256':hashes,'candidate_sha256':candidate[rel]})
                elif validation_policy and rel in validation_policy[0]['reviewed_legacy_paths']:
                    hashes = validation_policy[0]['reviewed_legacy_paths'][rel]
                    # Never execute, overwrite or adopt these local files. Avoid reading
                    # large historical archives/APKs; hash known historical text/script
                    # files and unmanifested local deployment/configuration files only.
                    actual = _stable_digest(root, rel) if hashes or rel.startswith(('deploy/','deploy048/','backend/')) else None
                    if legacy_records is not None:
                        legacy_records.append({'path':rel,'reason':'reviewed_legacy_path_validation_only','actual':actual,'historical_hash_match':actual in hashes if actual else None,'live_reconciliation_required':True})
                else:
                    findings.append({'path':rel,'reason':'unexpected_file_review_required'})
            except FileNotFoundError:
                if rel not in allowed and not LOG_FILE.fullmatch(rel):
                    findings.append({'path':rel,'reason':'inventory_scan_failed'})
            except (OSError, ValueError):
                findings.append({'path':rel,'reason':'inventory_scan_failed'})
    return sorted(findings,key=lambda x:x['path'])


def verify(root, manifest, *, strict_inventory=False, runtime_files=(), validation_policy=None):
    manifest = validate_manifest(manifest)
    root = Path(root).absolute()
    root_stat = root.lstat()
    if _unsafe(root_stat) or not stat.S_ISDIR(root_stat.st_mode):
        raise ValueError('Target root is not a regular directory')
    findings = []
    matched = 0
    for name, expected in sorted(manifest.items()):
        try:
            actual = _stable_digest(root, name)
            if actual != expected:
                findings.append({'path': name, 'reason': 'hash_mismatch', 'expected': expected, 'actual': actual})
            else:
                matched += 1
        except FileNotFoundError:
            findings.append({'path': name, 'reason': 'missing'})
        except (OSError, ValueError) as exc:
            findings.append({'path': name, 'reason': 'unsafe_or_unreadable', 'detail': str(exc)})
    excluded = []
    legacy = []
    if validation_policy and not strict_inventory:
        raise ValueError('Validation policy requires strict inventory')
    if strict_inventory: findings.extend(unexpected_inventory(root, manifest, runtime_files, excluded_dirs=excluded, validation_policy=validation_policy, legacy_records=legacy))
    return {'expected_paths': len(manifest), 'matched_paths': matched, 'expected_paths_match': not findings,
            'findings': findings, 'excluded_generated_runtime_directories': sorted(excluded),
            'unexpected_source_inventory_checked': strict_inventory, 'validation_only_legacy_inventory': bool(validation_policy),
            'legacy_files_requiring_live_reconciliation': sorted(legacy, key=lambda x:x['path']), 'live_install_authorized': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target_root', type=Path)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--installed', action='store_true', help='Reject unexpected installed inventory; never delete files')
    parser.add_argument('--validation-inventory', action='store_true', help='Reviewed local legacy files for isolated validation only; never live cutover')
    args = parser.parse_args()
    try:
        if args.validation_inventory and (not args.installed or args.manifest.name != 'BASELINE_SOURCE_SHA256.json'):
            raise ValueError('Legacy policy is restricted to installed baseline validation')
        policy = read_validation_policy(args.manifest) if args.validation_inventory else None
        report = verify(args.target_root, read_manifest(args.manifest), strict_inventory=args.installed, validation_policy=policy)
    except (ValueError, OSError) as exc:
        report = {'expected_paths_match': False, 'error': str(exc), 'live_install_authorized': False}
    print(json.dumps(report, indent=2))
    return 0 if report['expected_paths_match'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
