"""Bound stdout before materialization. Only the explicitly launched child is stopped."""
import subprocess
import threading
from time import monotonic


def capture(args,*,cwd,env,cap,timeout=15):
    if type(cap) is not int or not 1<=cap<=2*1024*1024 or not 0<timeout<=30:raise ValueError('Invalid subprocess limit')
    child=subprocess.Popen(args,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    data=bytearray();errors=[];end=monotonic()+timeout
    def read():
        try:
            while True:
                chunk=child.stdout.read1(min(65536,cap+1-len(data)))
                if not chunk:return
                data.extend(chunk)
                if len(data)>cap:raise ValueError('Extraction output exceeds safe size')
        except (OSError,ValueError) as exc:
            errors.append(exc)
            try:child.kill()
            except OSError:pass
        finally:child.stdout.close()
    reader=threading.Thread(target=read,daemon=True);reader.start()
    try:
        code=child.wait(timeout=max(.001,end-monotonic()))
        reader.join(timeout=max(0,end-monotonic()))
        if reader.is_alive():raise subprocess.TimeoutExpired(args,timeout)
        if errors:raise errors[0]
        if code:raise subprocess.CalledProcessError(code,args)
        return bytes(data)
    finally:
        if child.poll() is None:
            child.kill();child.wait(timeout=5)
        reader.join(timeout=1)
