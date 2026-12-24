"""Verify an explicitly pinned cumulative ZIP, extract into a new disposable tree.
No live project writes, subprocesses, provider calls or activation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
from zipfile import ZipFile
from check_m01_package import check
from verify_target05612 import validate_manifest, _no_duplicate_pairs, _unsafe

MANIFEST = 'PACKAGE_CONTENT_SHA256.json'
MAX_FILES = 10000
MAX_BYTES = 2 * 1024**3
MAX_ENTRY = 512 * 1024**2
# Bound the private copy before parsing untrusted ZIP metadata. Allow overhead
# above the uncompressed payload limit for headers and archive structures.
MAX_ARCHIVE_BYTES = MAX_BYTES + 64 * 1024**2


def stage_archive(archive, expected, destination):
    validate_manifest({'archive.zip': expected})
    archive = Path(archive).absolute()
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError('Staging destination must not exist')
    if not destination.parent.is_dir() or any(_unsafe(p.lstat()) for p in (destination.parent, *destination.parent.parents)):
        raise ValueError('Unsafe staging parent')
    if not archive.is_file() or _unsafe(archive.lstat()):
        raise ValueError('Expected regular archive')
    # Keep the same open handle between pin verification and parsing. Copy the
    # archive into private scratch first, so later archive changes cannot affect extraction.
    scratch = Path(tempfile.mkdtemp(prefix='.cw-m08-', dir=destination.parent))
    try:
        pinned = scratch / 'pinned.zip'
        digest = hashlib.sha256()
        copied = 0
        with archive.open('rb') as src, pinned.open('xb') as dst:
            for chunk in iter(lambda: src.read(1024 * 1024), b''):
                copied += len(chunk)
                if copied > MAX_ARCHIVE_BYTES:
                    raise ValueError('Archive byte limit exceeded')
                digest.update(chunk); dst.write(chunk)
        if digest.hexdigest() != expected:
            raise ValueError('Archive SHA-256 mismatch')
        tree = scratch / 'tree'; tree.mkdir()
        with ZipFile(pinned) as z:
            infos = z.infolist()
            names = [i.orig_filename for i in infos]
            if any(i.orig_filename != i.filename for i in infos):
                raise ValueError('ZIP member name normalized by runtime')
            if len(infos) > MAX_FILES or len(set(names)) != len(names) or sum(i.file_size for i in infos) > MAX_BYTES:
                raise ValueError('Archive inventory or size invalid')
            validate_manifest({n: '0'*64 for n in names})
            folded = {n.casefold() for n in names}
            directory_spellings = {}
            for i in infos:
                mode = i.external_attr >> 16
                if i.is_dir() or (stat.S_IFMT(mode) not in (0, stat.S_IFREG)) or i.flag_bits & 1 or i.file_size > MAX_ENTRY:
                    raise ValueError('Non-regular, encrypted or oversized archive entry')
                parts = i.filename.split('/')
                for j in range(1, len(parts)):
                    prefix = '/'.join(parts[:j]); key = prefix.casefold()
                    if key in folded:
                        raise ValueError('Archive file/directory collision')
                    # A/x and a/y do not collide as file names but alias the
                    # same directory on Windows. Reject rather than silently
                    # produce a different staged inventory across platforms.
                    if directory_spellings.setdefault(key, prefix) != prefix:
                        raise ValueError('Archive directory case alias')
            manifest_info = z.getinfo(MANIFEST)
            if manifest_info.file_size > 4 * 1024**2:
                raise ValueError('Manifest oversized')
            manifest = validate_manifest(json.loads(z.read(MANIFEST), object_pairs_hook=_no_duplicate_pairs))
            if set(names) != set(manifest) | {MANIFEST} or MANIFEST in manifest:
                raise ValueError('Archive content inventory mismatch')
            for i in infos:
                out = tree / i.filename; out.parent.mkdir(parents=True, exist_ok=True)
                h = hashlib.sha256(); size = 0
                with z.open(i) as src, out.open('xb') as dst:
                    for chunk in iter(lambda: src.read(1024*1024), b''):
                        size += len(chunk)
                        if size > i.file_size: raise ValueError('Archive entry size mismatch')
                        h.update(chunk); dst.write(chunk)
                if size != i.file_size or (i.filename != MANIFEST and h.hexdigest() != manifest[i.filename]):
                    raise ValueError('Archive entry fingerprint mismatch')
        report = check(tree)
        # Rename to a previously nonexistent destination. Never write to a live tree.
        if destination.exists() or destination.is_symlink():
            raise ValueError('Staging destination collision')
        tree.rename(destination)
        return {**report, 'archive_sha256': expected, 'staging_created': True, 'live_install_authorized': False}
    finally:
        shutil.rmtree(scratch)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive', required=True, type=Path)
    p.add_argument('--sha256', required=True)
    p.add_argument('--destination', required=True, type=Path)
    args = p.parse_args()
    try:
        print(json.dumps(stage_archive(args.archive, args.sha256.lower(), args.destination), indent=2))
    except Exception as exc:
        print(json.dumps({'staging_created':False, 'error_type':type(exc).__name__, 'installation_authorized':False}))
        return 2
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
