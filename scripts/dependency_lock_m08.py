"""Produce review-only Linux CPython 3.12 x86_64 wheel lock from pip resolution evidence.
Production and CI install only the reviewed lock, never this resolver's output automatically.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

HEADER = '# Campus Walk CPython 3.12 Linux x86_64 wheel lock; input-sha256: '
LINE = re.compile(r'([a-z0-9][a-z0-9-]*)(?:\[binary\])?==([A-Za-z0-9][A-Za-z0-9.!+_-]*) --hash=sha256:([a-f0-9]{64})')


def normalized(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def input_hash(requirements):
    return hashlib.sha256(Path(requirements).read_bytes()).hexdigest()


def verify(requirements, lock, *, check_versions=False):
    lines = Path(lock).read_text(encoding='utf-8').splitlines()
    if not lines or lines[0] != HEADER + input_hash(requirements):
        raise ValueError('Lock missing or not bound to exact requirements input')
    names = set(); versions = {}
    for line in lines[1:]:
        match = LINE.fullmatch(line)
        if not match or match[1] in names:
            raise ValueError('Invalid or duplicate pinned wheel requirement')
        names.add(match[1]); versions[match[1]] = match[2]
    # pip --require-hashes also checks the entire dependency closure.
    direct = {normalized(re.split(r'[\[<>=!~;\s]', s, 1)[0]) for s in Path(requirements).read_text().splitlines() if s.strip() and not s.startswith('#')}
    if not direct <= names or not any(line.startswith('psycopg[binary]==') for line in lines[1:]) or 'psycopg-binary' not in names:
        raise ValueError('Lock omits direct requirement')
    if check_versions:
        from pip._vendor.packaging.requirements import Requirement
        for raw in Path(requirements).read_text().splitlines():
            if raw.strip() and not raw.startswith('#'):
                req = Requirement(raw)
                if not req.specifier.contains(versions[normalized(req.name)], prereleases=False):
                    raise ValueError('Locked direct version outside approved input range')
    return len(names)


def generate(requirements, report, output):
    data = json.loads(Path(report).read_text())
    env = data['environment']
    if (env['python_version'], env['implementation_name'], env['sys_platform'], env['platform_machine']) != ('3.12', 'cpython', 'linux', 'x86_64'):
        raise ValueError('Wrong resolver platform; use production-equivalent Linux CPython 3.12 x86_64')
    rows = {}
    for item in data['install']:
        info = item['download_info']; meta = item['metadata']; name = normalized(meta['name'])
        digest = info.get('archive_info', {}).get('hashes', {}).get('sha256', '')
        row = f'{name}{"[binary]" if name == "psycopg" else ""}=={meta["version"]} --hash=sha256:{digest}'
        if (not info['url'].split('?')[0].endswith('.whl') or item.get('is_direct') or item.get('is_yanked') or name in rows or not LINE.fullmatch(row)):
            raise ValueError('Expected unique non-yanked registry wheels with SHA-256')
        rows[name] = row
    # The sole input extra, psycopg[binary], is preserved in its locked row.
    content = HEADER + input_hash(requirements) + '\n' + '\n'.join(rows[k] for k in sorted(rows)) + '\n'
    with Path(output).open('x', encoding='utf-8', newline='\n') as file:
        file.write(content)
    try:
        verify(requirements, output)
    except Exception:
        Path(output).unlink()
        raise


# Review-only evidence from the exact downloaded wheels, never from guessed
# release metadata. The separate security review is deliberately not an audit
# claim; an owner must review actual advisories before production approval.
def wheel_inventory(requirements, lock, wheel_dir):
    from email.parser import BytesParser
    from zipfile import ZipFile
    from pip._vendor.packaging.utils import parse_wheel_filename
    verify(requirements,lock,check_versions=True)
    expected={m[1]:(m[2],m[3]) for m in (LINE.fullmatch(x) for x in Path(lock).read_text().splitlines()[1:])}
    root=Path(wheel_dir)
    if not root.is_dir() or any(x.is_symlink() for x in (root,*root.parents)):raise ValueError('Unlinked wheel directory required')
    rows={}
    for f in root.iterdir():
        if f.is_symlink() or not f.is_file() or f.suffix!='.whl':raise ValueError('Only regular pinned wheels allowed')
        name,version,_,tags=parse_wheel_filename(f.name);name=normalized(name)
        if name not in expected or name in rows:raise ValueError('Unlisted or duplicate wheel')
        pin=expected[name]
        with f.open('rb') as inp:actual=hashlib.file_digest(inp,'sha256').hexdigest()
        if (str(version),actual)!=pin:raise ValueError('Wheel identity mismatch')
        with ZipFile(f) as archive:
            metas=[x for x in archive.infolist() if x.filename.endswith('.dist-info/METADATA')]
            if len(metas)!=1 or metas[0].file_size>2_000_000:raise ValueError('Wheel metadata missing or oversized')
            metadata=BytesParser().parsebytes(archive.read(metas[0]))
            if normalized(metadata.get('Name',''))!=name or metadata.get('Version')!=pin[0]:raise ValueError('Wheel metadata identity mismatch')
            license_expression=metadata.get('License-Expression')
            license_declared=metadata.get('License')
            classifiers=[x for x in metadata.get_all('Classifier',[]) if x.startswith('License ::')]
            rows[name]={'name':name,'version':pin[0],'sha256':actual,'compressed_bytes':f.stat().st_size,'uncompressed_bytes':sum(x.file_size for x in archive.infolist()),'license_expression':license_expression,'license_declared':license_declared,'license_classifiers':classifiers,'requires_python':metadata.get('Requires-Python'),'wheel_tags':sorted(str(t) for t in tags),'security_review':'pending','license_review':'pending'}
    if set(rows)!=set(expected):raise ValueError('Wheel inventory incomplete')
    return {'lock_sha256':input_hash(lock),'requirements_sha256':input_hash(requirements),'total_download_bytes':sum(x['compressed_bytes'] for x in rows.values()),'wheels':[rows[k] for k in sorted(rows)],'security_review_complete':False,'production_authorized':False}

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('requirements'); p.add_argument('lock'); p.add_argument('--report'); p.add_argument('--check-versions', action='store_true'); p.add_argument('--wheel-dir'); p.add_argument('--inventory')
    a = p.parse_args()
    if a.report:
        generate(a.requirements, a.report, a.lock)
    print('Verified pinned wheel rows:', verify(a.requirements, a.lock, check_versions=a.check_versions))
    if bool(a.wheel_dir)!=bool(a.inventory):p.error('Supply wheel directory and new inventory path together')
    if a.wheel_dir:
        result=wheel_inventory(a.requirements,a.lock,a.wheel_dir)
        with Path(a.inventory).open('x',encoding='utf-8') as output:json.dump(result,output,indent=2,sort_keys=True)


