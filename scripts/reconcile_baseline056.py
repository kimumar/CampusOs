"""Read-only baseline comparison and optional isolated source staging. Never deploys.
Run only against a trusted, quiescent local checkout and independently verified ZIP.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat

from mobile_preflight056 import inspect
from engineering_audit056 import unsafe_path, PATTERNS

BASELINES = ('054C', '055NE', '055NF')
ASSETS = ('campus_walk_icon.png', 'campus_walk_full_logo.png', 'campus_walk_mark.png',
          'campusos_icon_transparent.png', 'campusos_full_logo.png')
FIXED = tuple('mobile/assets/branding/' + p for p in ASSETS) + (
    'mobile/android/gradlew', 'mobile/android/gradlew.bat',
    'mobile/android/gradle/wrapper/gradle-wrapper.jar',
    'mobile/android/app/proguard-rules.pro')
RESOURCE = re.compile(r'mobile/android/app/src/main/res/(?:drawable(?:-[a-z0-9-]+)?/campus_walk_foreground\.(?:png|webp|xml)|mipmap(?:-[a-z0-9-]+)?/ic_launcher(?:_round)?\.(?:png|webp|xml))\Z')
LIMIT = 5 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def linked(path):
    # Windows directory junctions are not necessarily reported as symlinks.
    try:
        attributes = getattr(path.lstat(), 'st_file_attributes', 0)
    except FileNotFoundError:
        attributes = 0
    return bool(attributes & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)) or path.is_symlink() or getattr(path, 'is_junction', lambda: False)()


def read(root, name):
    p = PurePosixPath(name)
    if p.is_absolute() or not p.parts or '..' in p.parts or '\\' in name or ':' in name:
        raise ValueError('Unsafe relative path')
    path = root
    if linked(path) or any(linked(parent) for parent in path.parents):
        raise ValueError('Linked root or ancestor')
    for part in p.parts:
        path /= part
        if linked(path):
            raise ValueError('Linked path: ' + name)
    if not path.is_file():
        return None
    if path.stat().st_size > LIMIT:
        raise ValueError('Oversized path: ' + name)
    return path.read_bytes()


def load(root, name):
    data = read(root, name)
    if data is None:
        raise ValueError('Missing package manifest: ' + name)
    return json.loads(data)


def plan(package, baseline):
    package, baseline = Path(package).absolute(), Path(baseline).absolute()
    manifest = load(package, 'PACKAGE_SHA256.json')
    source = {k[7:]: v for k,v in manifest.items() if k.startswith('source/')}
    if not source:
        raise ValueError('Empty source manifest')
    for name, expected in manifest.items():
        data = read(package, name)
        if data is None or digest(data) != expected:
            raise ValueError('Package hash mismatch: ' + name)
    fingerprints = load(package, 'baseline/stable_source_fingerprints.json')
    comparisons, matches = {}, []
    for version in BASELINES:
        expected = load(package, 'baseline/'+version+'_RECONSTRUCTED_SHA256.json')
        missing, changed, newline = [], [], []
        for name, h in expected.items():
            data = read(baseline, name)
            if data is None:
                missing.append(name)
            elif digest(data) != h:
                stable = fingerprints[version].get(name)
                if stable and digest(data.replace(b'\r\n', b'\n')) == stable:
                    newline.append(name)
                else:
                    changed.append(name)
        collisions = []
        for name, h in source.items():
            if name not in expected:
                data = read(baseline, name)
                if data is not None and digest(data) != h:
                    collisions.append(name)
        comparisons[version] = {'missing':missing, 'changed':changed, 'newline_equivalent':newline,
                                'new_path_conflicts':collisions, 'checked':len(expected)}
        if not (missing or changed or collisions):
            matches.append(version)
    # A newer baseline may be a superset of an older one. Never guess if more than one matches.
    names = set(FIXED)
    res = baseline/'mobile/android/app/src/main/res'
    if res.is_dir() and not any(linked(p) for p in (res, *res.parents)):
        for directory in res.iterdir():
            if directory.is_dir() and not linked(directory):
                for p in directory.iterdir():
                    name = p.relative_to(baseline).as_posix()
                    if RESOURCE.fullmatch(name) and name not in source:
                        names.add(name)
    assets, missing_assets = {}, []
    for name in sorted(names):
        if name in source:
            continue
        data = read(baseline,name)
        if not data:
            if name in FIXED:
                missing_assets.append(name)
            continue
        if unsafe_path(Path(name)) or any(pattern.search(data) for pattern in PATTERNS.values()):
            raise ValueError('Unsafe asset: '+name)
        if name.endswith('.png') and not data.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError('Invalid PNG: '+name)
        if name.endswith('.jar') and not data.startswith(b'PK\x03\x04'):
            raise ValueError('Invalid wrapper JAR signature')
        assets[name] = digest(data)
    for label, predicate in (
        ('adaptive foreground',lambda n:'/drawable' in n and '/campus_walk_foreground.' in n),
        ('legacy launcher',lambda n:'/mipmap' in n and '-v26/' not in n and '/ic_launcher.' in n),
        ('legacy round launcher',lambda n:'/mipmap' in n and '-v26/' not in n and '/ic_launcher_round.' in n)):
        if not any(predicate(n) for n in assets):
            missing_assets.append(label)
    return {'package_manifest_sha256':digest(read(package,'PACKAGE_SHA256.json')),
            'source_files':len(source),'matches':matches,'comparisons':comparisons,
            'review_asset_hashes':assets,'missing_assets':missing_assets,
            'stage_eligible':len(matches)==1 and not missing_assets,
            'runtime_verified':False,'production_authorized':False}


def stage(package, baseline, destination, reviewed):
    package,baseline,destination = (Path(p).absolute() for p in (package,baseline,destination))
    if destination.exists() or linked(destination) or any(linked(p) for p in destination.parents):
        raise ValueError('Destination must be new and unlinked')
    if not destination.parent.is_dir():
        raise ValueError('Destination parent must exist')
    for root in (package,baseline):
        a,b = destination.resolve(),root.resolve()
        if a==b or a in b.parents or b in a.parents:
            raise ValueError('Destination must be separate from package and baseline')
    current = plan(package,baseline)
    if current != reviewed or not current['stage_eligible']:
        raise ValueError('Review changed or prerequisites unresolved')
    manifest = load(package,'PACKAGE_SHA256.json')
    destination.mkdir(exist_ok=False)
    try:
        for root, files, prefix in ((package,{k[7:]:v for k,v in manifest.items() if k.startswith('source/')},'source/'),
                                    (baseline,current['review_asset_hashes'],'')):
            for name, expected in files.items():
                if unsafe_path(Path(name)):
                    raise ValueError('Unsafe staging path: '+name)
                data=read(root,prefix+name)
                if data is None or digest(data)!=expected:
                    raise ValueError('Source changed during stage: '+name)
                target=destination/name
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open('xb') as f:
                    f.write(data)
                if name=='mobile/android/gradlew':
                    target.chmod(0o755)
        blockers=inspect(destination/'mobile',native=True)
        if blockers:
            raise ValueError('Staged preflight: '+ '; '.join(blockers))
        receipt = {'baseline':str(baseline), 'package_manifest_sha256':current['package_manifest_sha256'],
                   'files':{**{k[7:]:v for k,v in manifest.items() if k.startswith('source/')}, **current['review_asset_hashes']}}
        with (destination/'STAGE_RECEIPT_056.json').open('x',encoding='utf-8') as f:
            json.dump(receipt,f,indent=2)
        return {'staged':True,'source_files':current['source_files'],'recovered_assets':len(current['review_asset_hashes']),
                'runtime_verified':False,'production_authorized':False}
    except BaseException:
        # Only the new directory created by this invocation is removed.
        shutil.rmtree(destination)
        raise


def verify_stage(package, baseline, destination, reviewed):
    """Verify a fresh stage against the independently reviewed reconciliation plan.

    No generated files, linked directories or unreviewed executable/config files
    may enter the first validation run. Run only on a trusted quiescent host.
    """
    package, baseline, destination = (Path(p).absolute() for p in (package, baseline, destination))
    for root in (package, baseline):
        a, b = destination.resolve(), root.resolve()
        if a == b or a in b.parents or b in a.parents:
            raise ValueError('Stage must be separate from package and baseline')
    if not destination.is_dir() or any(linked(p) for p in (destination, *destination.parents)):
        raise ValueError('Stage or ancestor is missing or linked')
    current = plan(package, baseline)
    if current != reviewed or not current['stage_eligible']:
        raise ValueError('Reviewed plan changed or prerequisites unresolved')
    manifest = load(package, 'PACKAGE_SHA256.json')
    expected = {**{k[7:]:v for k,v in manifest.items() if k.startswith('source/')},
                **current['review_asset_hashes']}
    receipt = load(destination, 'STAGE_RECEIPT_056.json')
    if receipt != {'baseline':str(baseline), 'package_manifest_sha256':current['package_manifest_sha256'], 'files':expected}:
        raise ValueError('Staging receipt differs from reviewed plan')
    # Walk without following symlinks/reparse points, including empty directories.
    pending = [destination]
    actual = set()
    while pending:
        directory = pending.pop()
        for path in directory.iterdir():
            if linked(path):
                raise ValueError('Linked path in staging tree')
            if path.is_dir():
                pending.append(path)
            elif path.is_file():
                actual.add(path.relative_to(destination).as_posix())
            else:
                raise ValueError('Non-regular path in staging tree')
    if actual != set(expected) | {'STAGE_RECEIPT_056.json'}:
        raise ValueError('Unexpected or missing staging files; create a fresh stage')
    for name, sha in expected.items():
        data = read(destination, name)
        if data is None or digest(data) != sha:
            raise ValueError('Staged file hash differs from reviewed source: ' + name)
    return {'verified':True, 'files':len(expected), 'production_authorized':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('package',type=Path); p.add_argument('baseline',type=Path)
    m=p.add_mutually_exclusive_group(); m.add_argument('--stage',type=Path); m.add_argument('--verify-stage',type=Path)
    p.add_argument('--review',type=Path)
    a=p.parse_args()
    try:
        if a.verify_stage is not None:
            if a.review is None:
                raise ValueError('Explicit reviewed plan JSON required')
            result=verify_stage(a.package,a.baseline,a.verify_stage,json.loads(a.review.read_text(encoding='utf-8-sig')))
        elif a.stage is not None:
            if a.review is None:
                raise ValueError('Explicit reviewed plan JSON required')
            result=stage(a.package,a.baseline,a.stage,json.loads(a.review.read_text(encoding='utf-8-sig')))
        else:
            result=plan(a.package,a.baseline)
        print(json.dumps(result,indent=2)); return 0 if result.get('verified') or result.get('staged') or result.get('stage_eligible') else 2
    except (ValueError,OSError,KeyError,TypeError) as e:
        print(json.dumps({'error':str(e),'production_authorized':False})); return 2

if __name__=='__main__':
    raise SystemExit(main())
