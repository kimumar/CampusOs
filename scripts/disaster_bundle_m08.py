"""Encrypted disaster bundle payload validation. No live restore operations."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tarfile
from storage_guard_r124 import ensure_room,copy_stream

PAYLOAD = ('database.dump', 'media.tar', 'state.tar')
INVENTORY = 'database-inventory.jsonl'

def check_inventory(path, *, require_rows=False):
    seen=set(); table_formats=set()
    with Path(path).open(encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line)
            kind=row.get('kind'); name=row.get('name'); schema=row.get('schema')
            key=(kind,schema,name)
            if schema!='public' or not isinstance(name,str) or not name or key in seen:
                raise ValueError('Invalid database inventory identity')
            if kind=='table':
                fields={'kind','schema','name','rows'}
                has_digest='row_sha256' in row
                table_formats.add(has_digest)
                if (set(row)!=(fields|{'row_sha256'} if has_digest else fields) or type(row['rows']) is not int or row['rows']<0
                        or (has_digest and not re.fullmatch('[0-9a-f]{64}',str(row['row_sha256'])))):
                    raise ValueError('Invalid table inventory')
            elif kind=='sequence':
                if set(row)!={'kind','schema','name','last_value','is_called'} or type(row['last_value']) is not int or type(row['is_called']) is not bool:
                    raise ValueError('Invalid sequence inventory')
            else:raise ValueError('Unknown database inventory kind')
            seen.add(key)
    if not {('table','public','django_migrations'),('table','public','accounts_studentuser')}<=seen:
        raise ValueError('Required application tables missing from inventory')
    if len(table_formats)!=1 or (require_rows and table_formats!={True}):raise ValueError('Mixed or incomplete row digest inventory')
    return len(seen)



def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verify_tree(path, destination=None):
    """Verify tar members and optionally restore regular files into a new directory.
    No links, devices, path traversal, ownership or privileged permission restore.
    """
    seen = set(); count = 0
    if destination is not None:
        destination = Path(destination)
        destination.mkdir(mode=0o700)
    with tarfile.open(path, 'r:') as tar:
        for m in tar:
            name = m.name
            if name in ('.', './') and m.isdir():
                continue
            if name.startswith('./'):
                name = name[2:]
            p = PurePosixPath(name)
            if (not name or p.is_absolute() or '\\' in name or ':' in name or '..' in p.parts or not p.parts
                    or p.as_posix() != name.rstrip('/') or p.as_posix() in seen or not (m.isdir() or m.isfile())):
                raise ValueError('Unsafe or duplicate archive member')
            seen.add(p.as_posix())
            if destination is None:
                if m.isfile():
                    with tar.extractfile(m) as f:
                        for _ in iter(lambda: f.read(1024*1024), b''):
                            pass
            else:
                target = destination.joinpath(*p.parts)
                if m.isdir():
                    target.mkdir(parents=True, exist_ok=True, mode=0o700)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                    ensure_room(target.parent,m.size)
                    with tar.extractfile(m) as src:copy_stream(src,target)
                    os.chmod(target, 0o600)
            count += 1
    return count


def create(work, commit, image):
    work = Path(work)
    if not re.fullmatch('[0-9a-f]{40}', commit) or not re.fullmatch('sha256:[0-9a-f]{64}', image):
        raise ValueError('Missing exact application identity')
    payload = (*PAYLOAD, INVENTORY) if (work/INVENTORY).exists() else PAYLOAD
    if INVENTORY in payload:check_inventory(work/INVENTORY)
    version=1
    if INVENTORY in payload:
        version=2
        with (work/INVENTORY).open() as f:
            if any('row_sha256' in json.loads(line) for line in f):
                check_inventory(work/INVENTORY,require_rows=True);version=3
    meta = {'version': version, 'commit': commit, 'image_id': image, 'files': {}}
    for name in payload:
        p = work / name
        if not p.is_file() or p.is_symlink():
            raise ValueError('Missing payload')
        if name.endswith('.tar'):
            verify_tree(p)
        meta['files'][name] = {'sha256': digest(p), 'size': p.stat().st_size}
    if not (work/'database.dump').stat().st_size:
        raise ValueError('Empty database archive')
    ensure_room(work,sum(x['size'] for x in meta['files'].values())+1024*1024)
    with (work/'manifest.json').open('x') as f:
        json.dump(meta, f, sort_keys=True)
    with tarfile.open(work/'bundle.tar', 'x:') as tar:
        for name in (*payload, 'manifest.json'):
            tar.add(work/name, arcname=name, recursive=False)
    return meta


def restore(bundle, work):
    work = Path(work); work.mkdir(mode=0o700)
    with tarfile.open(bundle, 'r:') as tar:
        names = set()
        for m in tar:
            if m.name not in (*PAYLOAD, INVENTORY, 'manifest.json') or m.name in names or not m.isfile():
                raise ValueError('Unexpected bundle member')
            names.add(m.name)
            if m.name == 'manifest.json' and m.size > 16384:
                raise ValueError('Manifest oversized')
            ensure_room(work,m.size)
            with tar.extractfile(m) as src:copy_stream(src,work/m.name)
    meta = json.loads((work/'manifest.json').read_text())
    payload = (*PAYLOAD, INVENTORY) if meta.get('version') in (2,3) else PAYLOAD
    if names != set((*payload, 'manifest.json')):
        raise ValueError('Missing or unexpected bundle member')
    if (meta.get('version') not in (1,2,3) or set(meta['files']) != set(payload)
            or not re.fullmatch('[0-9a-f]{40}', meta['commit']) or not re.fullmatch('sha256:[0-9a-f]{64}', meta['image_id'])):
        raise ValueError('Invalid bundle manifest')
    for name in payload:
        p = work/name
        if meta['files'][name] != {'sha256': digest(p), 'size': p.stat().st_size}:
            raise ValueError('Payload mismatch')
    if INVENTORY in payload:check_inventory(work/INVENTORY,require_rows=meta['version']==3)
    for name in ('media', 'state'):
        verify_tree(work/(name+'.tar'), work/name)
    return meta


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); sub = p.add_subparsers(dest='mode', required=True)
    c = sub.add_parser('create'); c.add_argument('work'); c.add_argument('commit'); c.add_argument('image')
    r = sub.add_parser('restore'); r.add_argument('bundle'); r.add_argument('work')
    a = p.parse_args()
    if a.mode == 'create': create(a.work, a.commit, a.image)
    else: restore(a.bundle, a.work)
    print('Bundle payload verified; no live restore performed.')
