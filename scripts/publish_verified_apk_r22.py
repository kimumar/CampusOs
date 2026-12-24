"""Create-only, verified APK delivery, safe to retry after receipt interruption."""
import argparse, hashlib, os, re, tempfile
from pathlib import Path
from verify_target05612 import _unsafe
from m01_install_transaction import sha


def regular(path):
    path=Path(path).absolute()
    if not path.is_file() or any(_unsafe(p.lstat()) for p in (path,*path.parents)):
        raise ValueError('Unsafe APK file or ancestor')
    return path


def publish(source,destination,expected):
    source=regular(source);destination=Path(destination).absolute()
    if not re.fullmatch(r'[a-f0-9]{64}',expected):raise ValueError('Invalid APK SHA-256')
    if not destination.parent.is_dir() or any(_unsafe(p.lstat()) for p in (destination.parent,*destination.parent.parents)):
        raise ValueError('Unsafe APK destination')
    if sha(source)!=expected:raise ValueError('Retained APK fingerprint mismatch')
    if destination.exists() or destination.is_symlink():
        if sha(regular(destination))!=expected:raise ValueError('Existing APK differs; preserve for review')
        return 'already_verified'
    fd,name=tempfile.mkstemp(prefix='.cw-apk-',suffix='.partial',dir=destination.parent)
    tmp=Path(name)
    try:
        h=hashlib.sha256()
        with os.fdopen(fd,'wb') as out, source.open('rb') as inp:
            for block in iter(lambda:inp.read(1024*1024),b''):
                h.update(block);out.write(block)
            out.flush();os.fsync(out.fileno())
        if h.hexdigest()!=expected or sha(tmp)!=expected:raise ValueError('APK copy fingerprint mismatch')
        try:os.link(tmp,destination)
        except FileExistsError:
            if sha(regular(destination))!=expected:raise ValueError('Concurrent APK destination differs')
        if sha(regular(destination))!=expected:raise ValueError('Published APK fingerprint mismatch')
        return 'verified'
    finally:tmp.unlink(missing_ok=True)


def probe(directory):
    directory=Path(directory).absolute()
    if not directory.is_dir() or any(_unsafe(p.lstat()) for p in (directory,*directory.parents)):
        raise ValueError('Unsafe publication directory')
    with tempfile.TemporaryDirectory(prefix='.cw-publication-probe-',dir=directory) as temp:
        temp=Path(temp);source=temp/'source';source.write_bytes(b'Campus Walk publication fixture')
        destination=temp/'published'
        if publish(source,destination,sha(source))!='verified' or publish(source,destination,sha(source))!='already_verified':
            raise RuntimeError('Create-only publication probe failed')
    return True


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path);parser.add_argument('--destination',type=Path);parser.add_argument('--sha256');parser.add_argument('--probe',type=Path)
    a=parser.parse_args()
    if a.probe:
        if any((a.source,a.destination,a.sha256)):parser.error('Probe and publish are separate operations')
        probe(a.probe);print('CREATE-ONLY PUBLICATION PREFLIGHT PASSED')
    else:
        if not all((a.source,a.destination,a.sha256)):parser.error('Source, destination and SHA-256 required')
        print('APK DELIVERY: '+publish(a.source,a.destination,a.sha256.lower()))
