"""Read-only managed local database profile contract; never print credentials.

R10 records a top-level db path; DATABASE_URL is optional for its local
config.settings fallback. This verifies declared configuration, not the live
process's effective environment or open SQLite file handles.
"""
import argparse
import json
import os
from pathlib import Path
import stat
import sys


class ProfileError(ValueError):
    pass


def read_profile(path):
    try:
        obj = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        raise ProfileError('Managed runtime profile unreadable or invalid JSON') from None
    if not isinstance(obj, dict):
        raise ProfileError('Managed runtime profile must be an object')
    return obj


def verify(profile, root, inherited=None, require_explicit=False):
    root = Path(root).resolve(strict=True)
    expected = root / 'backend' / 'local_dev.sqlite3'
    env = profile.get('env')
    if not isinstance(env, dict):
        raise ProfileError('Managed runtime profile lacks environment mapping')
    for field in ('root', 'db'):
        if not isinstance(profile.get(field), str) or not profile[field]:
            raise ProfileError('Managed runtime profile lacks project or database identity')
    if not Path(profile['root']).is_absolute() or Path(profile['root']).resolve(strict=True) != root:
        raise ProfileError('Managed runtime project root differs from target')
    declared = Path(profile['db'])
    if not declared.is_absolute() or os.path.normcase(os.path.abspath(declared)) != os.path.normcase(str(expected)):
        raise ProfileError('Managed runtime database is not the expected local_dev.sqlite3 path')
    for path in (root / 'backend', expected):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400):
            raise ProfileError('Managed database or backend is linked; refusing ambiguous identity')
    if not expected.is_file() or expected.resolve(strict=True) != expected:
        raise ProfileError('Managed local SQLite file is missing or has ambiguous identity')
    if str(env.get('DJANGO_DEBUG', '')).lower() not in ('1', 'true'):
        raise ProfileError('Managed runtime is not explicitly local debug configuration')
    canonical = 'sqlite:///' + expected.as_posix()
    # Refuse conflicting explicit URLs rather than guessing their semantics.
    # Case-fold only on Windows; SQLite paths are case sensitive on POSIX.
    for mapping, label in ((env, 'Managed profile'), (inherited or {}, 'Installer environment')):
        if mapping.get('CW_DB_HOST') or str(mapping.get('CAMPUS_WALK_PRODUCTION_SECURITY', '')).lower() in ('1', 'true'):
            raise ProfileError(label + ' indicates nonlocal production database configuration')
        settings = mapping.get('DJANGO_SETTINGS_MODULE')
        if settings not in (None, '', 'config.settings'):
            raise ProfileError(label + ' selects unsupported Django settings')
        if 'DATABASE_URL' in mapping:
            url = mapping['DATABASE_URL']
            # The managed installer historically emits this exact URL form.
            if (not isinstance(url, str) or not url.startswith('sqlite:///')
                    or '\\' in url or os.path.normcase(url) != os.path.normcase(canonical)):
                raise ProfileError(label + ' DATABASE_URL conflicts with the verified local SQLite path')
    if require_explicit and 'DATABASE_URL' not in env:
        raise ProfileError('Live cutover needs explicit database binding or independently verified effective runtime database; not authorized')
    return {'declared_database_verified': True,
            'database_url_mode': 'explicit_local' if 'DATABASE_URL' in env else 'r10_local_default',
            'effective_running_database_verified': False,
            'installation_authorized': False}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--profile', required=True)
    p.add_argument('--root', required=True)
    p.add_argument('--require-explicit', action='store_true')
    a = p.parse_args()
    try:
        result = verify(read_profile(a.profile), a.root, os.environ, a.require_explicit)
    except ProfileError as exc:
        print('DATABASE PROFILE CHECK FAILED: ' + str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, RuntimeError):
        print('DATABASE PROFILE CHECK FAILED: missing, inaccessible or invalid local database identity', file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
