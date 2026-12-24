"""Create an encrypted recovery capsule of explicitly reviewed host secrets.
Only private root-owned regular files, no links or directories; restore to a new
private staging directory, never overwrite production. GPG recipient secret key
must be held independently. Do not upload capsule or decrypted files to chat.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import tempfile

LABEL=re.compile(r'[a-z][a-z0-9_-]{0,63}\Z')
LIMIT=32*1024*1024


def read_private(path):
    path=Path(path)
    if not path.is_absolute() or any(p.is_symlink() for p in (path,*path.parents)):
        raise ValueError('Absolute non-linked private source required')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode & 0o077 or st.st_size>LIMIT:
            raise ValueError('Root-owned private regular file required')
        data=f.read(LIMIT+1)
        if len(data)!=st.st_size:raise ValueError('Source changed or oversized')
        return data


def pack(entries,output,reader=read_private):
    if not isinstance(entries,dict) or not entries or len(entries)>64 or any(not LABEL.fullmatch(k) for k in entries):raise ValueError('Explicit labelled recovery inventory required')
    from io import BytesIO
    meta={}
    with tarfile.open(output,'x:') as tar:
        for label,path in sorted(entries.items()):
            data=reader(path);meta[label]={'size':len(data),'sha256':hashlib.sha256(data).hexdigest()}
            member=tarfile.TarInfo(label);member.size=len(data);member.mode=0o600;tar.addfile(member,BytesIO(data))
        data=json.dumps({'schema':1,'files':meta},sort_keys=True).encode()
        member=tarfile.TarInfo('manifest.json');member.size=len(data);member.mode=0o600;tar.addfile(member,BytesIO(data))
    return len(meta)


def unpack(archive,dest):
    dest=Path(dest)
    with tarfile.open(archive,'r:') as tar:
        members=tar.getmembers();names=[m.name for m in members]
        if len(names)!=len(set(names)) or not 2<=len(names)<=65 or 'manifest.json' not in names or any(not m.isfile() or m.size>LIMIT or (m.name!='manifest.json' and not LABEL.fullmatch(m.name)) for m in members):raise ValueError('Invalid recovery capsule inventory')
        manifest=json.load(tar.extractfile('manifest.json'))
        if set(manifest)!={'schema','files'} or manifest['schema']!=1 or set(manifest['files'])!=set(names)-{'manifest.json'}:raise ValueError('Manifest mismatch')
        # Validate before writing anything; maximum bounded per-entry size.
        for name,meta in manifest['files'].items():
            data=tar.extractfile(name).read()
            if meta!={'size':len(data),'sha256':hashlib.sha256(data).hexdigest()}:raise ValueError('Capsule content mismatch')
        dest.mkdir(mode=0o700,exist_ok=False)
        for name in manifest['files']:
            fd=os.open(dest/name,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            with os.fdopen(fd,'wb') as f:f.write(tar.extractfile(name).read());f.flush();os.fsync(f.fileno())
    return len(manifest['files'])


def main():
    if os.name!='posix' or os.geteuid()!=0:raise ValueError('Root-controlled Linux recovery host required')
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    c=sub.add_parser('encrypt');c.add_argument('inventory',type=Path);c.add_argument('recipient');c.add_argument('output',type=Path)
    r=sub.add_parser('stage');r.add_argument('ciphertext',type=Path);r.add_argument('sha256');r.add_argument('destination',type=Path)
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='cw-private-recovery-') as tmp:
        archive=Path(tmp)/'capsule.tar'
        if a.mode=='encrypt':
            if not re.fullmatch(r'(?:[A-Fa-f0-9]{40}|[A-Fa-f0-9]{64})',a.recipient) or a.output.exists() or a.output.is_symlink():raise ValueError('Reviewed GPG recipient and new ciphertext path required')
            n=pack(json.loads(read_private(a.inventory)),archive)
            cipher=Path(tmp)/'capsule.gpg'
            subprocess.run(['gpg','--batch','--no-tty','--trust-model','always','--recipient',a.recipient,'--output',str(cipher),'--encrypt',str(archive)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            fd=os.open(a.output,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            with os.fdopen(fd,'wb') as f:
                data=cipher.read_bytes();f.write(data);f.flush();os.fsync(f.fileno())
            print(json.dumps({'encrypted_files':n,'ciphertext_sha256':hashlib.sha256(data).hexdigest()}))
        else:
            if not re.fullmatch('[a-f0-9]{64}',a.sha256) or a.ciphertext.is_symlink():raise ValueError('Reviewed ciphertext digest required')
            cipher=Path(tmp)/'capsule.gpg'
            data=a.ciphertext.read_bytes()
            if hashlib.sha256(data).hexdigest()!=a.sha256:raise ValueError('Ciphertext mismatch')
            cipher.write_bytes(data)
            subprocess.run(['gpg','--batch','--no-tty','--output',str(archive),'--decrypt',str(cipher)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            print(json.dumps({'staged_files':unpack(archive,a.destination),'live_configuration_changed':False}))

if __name__=='__main__':
    try:main()
    except (ValueError,OSError,TypeError,KeyError,subprocess.CalledProcessError):raise SystemExit('Recovery capsule refused; review private local evidence.')
