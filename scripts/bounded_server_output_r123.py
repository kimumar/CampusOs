"""Drain managed server stdout/stderr to finite files without stopping server.
No log deletion: a full diagnostic inventory requires explicit owner archival.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import shutil
import sys
import threading

STREAM_CAP=4*1024*1024
MAX_STREAMS=16
MARKER=b'\n[Campus Walk: diagnostic limit reached; later stream bytes not retained]\n'


def drain(source,destination,cap=STREAM_CAP):
    if cap<=len(MARKER):raise ValueError('Invalid log cap')
    remaining=cap-len(MARKER);truncated=False
    while True:
        chunk=source.read(65536)
        if not chunk:break
        if not truncated:
            keep=chunk[:remaining]
            destination.write(keep);remaining-=len(keep)
            if len(keep)!=len(chunk):destination.write(MARKER);truncated=True
            destination.flush()
    return truncated


def run(launcher,profile,launcher_hash,profile_hash,directory,token):
    for p,h in ((launcher,launcher_hash),(profile,profile_hash)):
        if hashlib.sha256(Path(p).read_bytes()).hexdigest()!=h.lower():raise ValueError('Pinned runtime identity changed')
    if len(token)!=32 or any(c not in '0123456789abcdef' for c in token):raise ValueError('Invalid diagnostic identity')
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    if directory.is_symlink() or shutil.disk_usage(directory).free<64*1024*1024+2*STREAM_CAP:raise RuntimeError('Insufficient safe diagnostic storage')
    lock=directory/'active.lock';fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    try:
        os.write(fd,str(os.getpid()).encode());os.close(fd);fd=None
        streams=list(directory.glob('server-*.log'))
        if len(streams)+2>MAX_STREAMS:raise RuntimeError('Diagnostic inventory full: archive retained logs before restart')
        with (directory/('server-'+token+'.out.log')).open('xb') as out,(directory/('server-'+token+'.err.log')).open('xb') as err:
            child=subprocess.Popen([sys.executable,'-I','-B',launcher,'serve',profile],stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.DEVNULL)
            errors=[]
            def consume(src,dest):
                try:drain(src,dest)
                except Exception as exc:
                    errors.append(exc)
                    # Continue draining even if storage fails, avoiding a server pipe deadlock.
                    while src.read(65536):pass
                finally:src.close()
            threads=[threading.Thread(target=consume,args=(child.stdout,out)),threading.Thread(target=consume,args=(child.stderr,err))]
            for t in threads:t.start()
            rc=child.wait()
            for t in threads:t.join()
            return 1 if errors else rc
    finally:
        if fd is not None:os.close(fd)
        lock.unlink(missing_ok=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('launcher');p.add_argument('profile');p.add_argument('launcher_hash');p.add_argument('profile_hash');p.add_argument('directory');p.add_argument('token');a=p.parse_args()
    sys.exit(run(a.launcher,a.profile,a.launcher_hash,a.profile_hash,a.directory,a.token))
