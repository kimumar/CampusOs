"""Pin, acquire and install the publisher's standalone Windows runtime.
No arbitrary URL, executable, auto-update, paid API, or shell installer.
Archive and extracted dependency tree are verified on each managed acquisition.
"""
import hashlib
import os
import platform
import re
import shutil
import stat
import tempfile
import time
import urllib.request
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from zipfile import ZipFile
from cwic.local_model_identity_r127 import file_digest
from cwic.optional_transport_r123 import BoundedHTTPSHandler

VERSION='0.40.21'
# Official release, 2026-12-04, https://github.com/ollama/ollama/releases/tag/v0.40.21
PINS={
    'amd64':('fa72024c5efea1161a595d09838e045f2a100feb8ab0c01f4d5b3c9d92c64130',2_000_000_000,6_000_000_000),
    'arm64':('6cd6e85c7a18a6d18bd16e0396bb920c8edadbdeda35b8cb021b8c4eb05a5d66',600_000_000,2_000_000_000),
}
MAX_ENTRIES=4096
HOSTS={'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}


def arch_for(machine):
    key=machine.lower()
    if key in ('amd64','x86_64'):return 'amd64'
    if key in ('arm64','aarch64'):return 'arm64'
    raise ValueError('Unsupported Windows architecture')


def allowed_url(url):
    p=urlsplit(url)
    return p.scheme=='https' and p.hostname in HOSTS and p.username is None and p.password is None and p.port in (None,443)


class Redirect(urllib.request.HTTPRedirectHandler):
    max_redirections=5
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed_url(newurl):raise ValueError('Untrusted runtime redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def unlinked(p):
    p=Path(p)
    for part in (p,*p.parents):
        if part.is_symlink() or (part.exists() and getattr(part.lstat(),'st_file_attributes',0)&0x400):raise ValueError('Linked runtime path refused')
    return p


def download(root,arch,*,opener=None,clock=time.monotonic):
    pin,cap,_=PINS[arch]
    name=f'ollama-windows-{arch}.zip';dest=unlinked(root/name)
    if dest.exists():
        if not dest.is_file() or dest.stat().st_size>cap or file_digest(dest)!=pin:raise ValueError('Existing runtime archive identity mismatch')
        return dest
    url=f'https://github.com/ollama/ollama/releases/download/v{VERSION}/{name}'
    if opener is None:opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),Redirect(),BoundedHTTPSHandler())
    fd,tmp=tempfile.mkstemp(prefix='.cw-runtime-',dir=root)
    try:
        total=0;h=hashlib.sha256();start=clock()
        with os.fdopen(fd,'wb') as out,opener.open(url,timeout=20) as response:
            if response.status!=200 or not allowed_url(response.geturl()):raise ValueError('Untrusted runtime response')
            length=response.headers.get('Content-Length')
            if length is not None and (not length.isascii() or not length.isdecimal() or len(length)>10 or not 0<int(length)<=cap):raise ValueError('Runtime download size rejected')
            while True:
                if clock()-start>1800:raise TimeoutError('Runtime download deadline')
                chunk=(getattr(response,'read1',None) or response.read)(min(1024*1024,cap+1-total))
                if not isinstance(chunk,bytes):raise ValueError('Invalid runtime bytes')
                if not chunk:break
                total+=len(chunk)
                if total>cap:raise ValueError('Runtime download exceeds cap')
                h.update(chunk);out.write(chunk)
            if clock()-start>1800 or total==0 or (length is not None and total!=int(length)) or h.hexdigest()!=pin:raise ValueError('Runtime download fingerprint mismatch')
            out.flush();os.fsync(out.fileno())
        os.link(tmp,dest)
        return dest
    finally:os.unlink(tmp)


def members(archive,cap):
    infos=archive.infolist()
    if not 1<=len(infos)<=MAX_ENTRIES:raise ValueError('Invalid runtime archive inventory')
    seen={};spellings={};files={};total=0
    for info in infos:
        if info.orig_filename!=info.filename:raise ValueError('Truncated runtime ZIP name')
        raw=info.filename.rstrip('/')
        parts=raw.split('/')
        if not raw or len(raw)>220 or any(not re.fullmatch(r'[A-Za-z0-9_. +()-]+',x) or x in ('.','..') or x.endswith((' ','.')) or x.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))} for x in parts):raise ValueError('Unsafe runtime ZIP path')
        kind=stat.S_IFMT(info.external_attr>>16)
        if kind not in (0,stat.S_IFREG,stat.S_IFDIR) or info.flag_bits&1 or (info.external_attr&0x400):raise ValueError('Unsafe runtime ZIP member')
        key=raw.casefold()
        if key in seen:raise ValueError('Duplicate runtime ZIP path')
        seen[key]=info.is_dir();spellings[key]=raw
        if not info.is_dir():
            total+=info.file_size
            if total>cap or info.file_size<0:raise ValueError('Runtime extraction cap exceeded')
            files[raw]=info
    # Reject file/directory collisions, including implicit directory casing.
    dirs={}
    for raw in seen:
        for parent in PurePosixPath(raw).parents:
            k=parent.as_posix()
            if k!='.' and k in seen and not seen[k]:raise ValueError('Runtime file-directory collision')
    for raw in spellings.values():
        for parent in PurePosixPath(raw).parents:
            k=parent.as_posix()
            if k=='.':continue
            if (k.casefold() in spellings and spellings[k.casefold()]!=k) or (k.casefold() in dirs and dirs[k.casefold()]!=k):raise ValueError('Runtime directory case collision')
            dirs[k.casefold()]=k
    if 'ollama.exe' not in files:raise ValueError('Expected standalone Ollama executable missing')
    return files,total


def verify_tree(archive,root,cap,*,extract=False):
    with ZipFile(archive) as z:
        files,_=members(z,cap)
        if not extract:
            actual=set()
            for p in root.rglob('*'):
                unlinked(p)
                if p.is_file():actual.add(p.relative_to(root).as_posix())
                elif not p.is_dir():raise ValueError('Invalid runtime tree entry')
            if actual!=set(files):raise ValueError('Runtime dependency inventory mismatch')
        for name,info in files.items():
            path=unlinked(root/name);h=hashlib.sha256();count=0
            if extract:
                path.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as source:
                if extract:
                    with path.open('xb') as out:
                        while chunk:=source.read(1024*1024):
                            count+=len(chunk)
                            if count>info.file_size:raise ValueError('Runtime member overflow')
                            h.update(chunk);out.write(chunk)
                else:
                    while chunk:=source.read(1024*1024):
                        count+=len(chunk)
                        if count>info.file_size:raise ValueError('Runtime member overflow')
                        h.update(chunk)
            if count!=info.file_size or not path.is_file() or path.stat().st_size!=count or file_digest(path)!=h.hexdigest():raise ValueError('Runtime dependency fingerprint mismatch')
    return root/'ollama.exe'


def provision(root,arch=None,*,opener=None):
    root=unlinked(root)
    if not root.is_absolute() or not root.is_dir():raise ValueError('Protected runtime root required')
    arch=arch or arch_for(platform.machine());pin,download_cap,unpack_cap=PINS[arch]
    dest=unlinked(root/f'ollama-{VERSION}-{arch}')
    archive_path=root/f'ollama-windows-{arch}.zip'
    needed=(0 if archive_path.exists() else download_cap)+(0 if dest.exists() else unpack_cap)+700_000_000
    if shutil.disk_usage(root).free<needed:raise ValueError('Insufficient runtime staging disk')
    archive=download(root,arch,opener=opener)
    if dest.exists():
        if not dest.is_dir():raise ValueError('Runtime install path collision')
        exe=verify_tree(archive,dest,unpack_cap)
    else:
        temp=Path(tempfile.mkdtemp(prefix='.cw-runtime-tree-',dir=root))
        try:
            verify_tree(archive,temp,unpack_cap,extract=True)
            if file_digest(archive)!=pin:raise ValueError('Runtime archive changed during extraction')
            if os.path.lexists(dest):raise ValueError('Runtime install race')
            temp.rename(dest)
        finally:
            if temp.exists():shutil.rmtree(temp)
        exe=verify_tree(archive,dest,unpack_cap)
    return {'ollama_executable':exe,'runtime_sha256':file_digest(exe),'daemon_version':VERSION}
