"""Extract/verify an explicitly reviewed release ZIP without trusting ZIP paths."""
import argparse
import hashlib
import shutil
import stat
from pathlib import Path
from zipfile import ZipFile

MAX_FILES=10000
MAX_BYTES=1024**3

def digest_file(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def inventory(z):
    files={};seen=set();size=0
    for entry in z.infolist():
        name=entry.orig_filename
        if name != entry.filename:
            raise ValueError('ZIP member name normalized by runtime')
        if entry.is_dir() or not name or any(c in name for c in '\\:\x00') or any(p in ('','.','..') or p.endswith((' ','.')) for p in name.split('/')):
            raise ValueError('Unsafe ZIP member')
        mode=entry.external_attr>>16
        if stat.S_IFMT(mode) not in (0,stat.S_IFREG) or entry.flag_bits&1:raise ValueError('Nonregular or encrypted ZIP member')
        folded=name.casefold()
        if folded in seen:raise ValueError('Duplicate ZIP member')
        seen.add(folded);files[name]=entry;size+=entry.file_size
        if len(files)>MAX_FILES or size>MAX_BYTES:raise ValueError('ZIP exceeds reviewed bounds')
    for name in files:
        parts=name.casefold().split('/')
        if any('/'.join(parts[:i]) in seen for i in range(1,len(parts))):raise ValueError('ZIP path collision')
    return files

def exact(archive,root,expected,extract=False):
    archive=Path(archive);root=Path(root)
    if not isinstance(expected,str) or len(expected)!=64 or digest_file(archive)!=expected:raise ValueError('Archive SHA-256 mismatch')
    with ZipFile(archive) as z:
        files=inventory(z)
        if extract:
            root.mkdir(parents=False,exist_ok=False)
            try:
                for name,entry in files.items():
                    dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(entry) as src,dest.open('xb') as out:shutil.copyfileobj(src,out)
            except BaseException:
                shutil.rmtree(root);raise
        paths=list(root.rglob('*'))
        if root.is_symlink() or any(p.is_symlink() for p in paths):raise ValueError('Linked extracted member')
        if {p.relative_to(root).as_posix() for p in paths if p.is_file()}!=set(files):raise ValueError('Extracted inventory differs from reviewed archive')
        for name,entry in files.items():
            with z.open(entry) as f:expected_member=hashlib.file_digest(f,'sha256').hexdigest()
            if digest_file(root/name)!=expected_member:raise ValueError('Extracted member differs: '+name)
    return len(files)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);p.add_argument('root',type=Path);p.add_argument('sha256');p.add_argument('--extract',action='store_true');a=p.parse_args();print('Exact archive members verified:',exact(a.archive,a.root,a.sha256,a.extract))
