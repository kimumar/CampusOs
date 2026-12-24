"""Read-only check of source prerequisites; not a build or signing acceptance."""
import argparse
import json
from pathlib import Path
import re


def inspect(root, native=False):
    root = Path(root)
    pubspec = root / 'pubspec.yaml'
    if not pubspec.is_file():
        return ['Missing pubspec.yaml']
    # This project's declared assets are literal single-file entries.
    paths = re.findall(r'^    - (assets/[A-Za-z0-9_./-]+)\s*$', pubspec.read_text(encoding='utf-8'), re.M)
    blockers = []
    if not paths:
        blockers.append('No recognized literal asset declarations; review pubspec')
    required = ['pubspec.lock', *paths]
    if native:
        required += ['android/gradlew', 'android/gradlew.bat', 'android/gradle/wrapper/gradle-wrapper.jar', 'android/app/proguard-rules.pro']
    for name in required:
        target = root / name
        if '..' in Path(name).parts or not target.is_file() or target.is_symlink() or target.stat().st_size == 0:
            blockers.append('Missing or invalid prerequisite: ' + name)
        elif name.endswith('.png'):
            with target.open('rb') as f:
                if f.read(8) != b'\x89PNG\r\n\x1a\n':
                    blockers.append('Invalid PNG signature: ' + name)
    if native:
        res = root / 'android/app/src/main/res'
        if not any(p.is_file() and p.stat().st_size for p in res.glob('drawable*/campus_walk_foreground.*')):
            blockers.append('Missing Android adaptive icon foreground')
        for icon in ('ic_launcher', 'ic_launcher_round'):
            if not any(p.is_file() and p.stat().st_size and '-v26' not in p.parent.name for p in res.glob('mipmap*/'+icon+'.*')):
                blockers.append('Missing pre-v26 launcher icon: '+icon)
    return blockers


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mobile_root', type=Path)
    p.add_argument('--native', action='store_true')
    args = p.parse_args()
    blockers = inspect(args.mobile_root, args.native)
    print(json.dumps({'prerequisites_present': not blockers, 'blockers': blockers,
                      'runtime_verified': False, 'production_authorized': False}, indent=2))
    return 2 if blockers else 0


if __name__ == '__main__':
    raise SystemExit(main())
