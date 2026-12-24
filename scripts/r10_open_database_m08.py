"""Read-only Windows Restart Manager file-use proof for the verified R10 listener.
No termination, handle duplication, registry change or database writes.
Refuse if the verified listener is not observed using the intended SQLite file.
"""
import argparse,ctypes,json,os,time,threading,urllib.request
from pathlib import Path
from m01_install_transaction import sha
from verify_target05612 import _unsafe


def file_users(path):
    if os.name!='nt':raise RuntimeError('Windows Restart Manager required')
    from ctypes import wintypes as w
    class Unique(ctypes.Structure):_fields_=[('pid',w.DWORD),('start',w.FILETIME)]
    class Info(ctypes.Structure):_fields_=[('process',Unique),('app',w.WCHAR*256),('service',w.WCHAR*64),('type',w.DWORD),('status',w.ULONG),('session',w.DWORD),('restartable',w.BOOL)]
    rm=ctypes.WinDLL('Rstrtmgr.dll');d=w.DWORD();key=ctypes.create_unicode_buffer(33)
    start=rm.RmStartSession;start.argtypes=[ctypes.POINTER(w.DWORD),w.DWORD,w.LPWSTR];start.restype=w.DWORD
    register=rm.RmRegisterResources;register.argtypes=[w.DWORD,w.UINT,ctypes.POINTER(w.LPCWSTR),w.UINT,ctypes.POINTER(Unique),w.UINT,ctypes.POINTER(w.LPCWSTR)];register.restype=w.DWORD
    get=rm.RmGetList;get.argtypes=[w.DWORD,ctypes.POINTER(w.UINT),ctypes.POINTER(w.UINT),ctypes.POINTER(Info),ctypes.POINTER(w.DWORD)];get.restype=w.DWORD
    end=rm.RmEndSession;end.argtypes=[w.DWORD];end.restype=w.DWORD
    if start(ctypes.byref(d),0,key):raise RuntimeError('Restart Manager session failed')
    try:
        files=(w.LPCWSTR*1)(str(path))
        if register(d,1,files,0,None,0,None):raise RuntimeError('Database file registration failed')
        for _ in range(5):
            needed=w.UINT();count=w.UINT();reason=w.DWORD()
            code=get(d,ctypes.byref(needed),ctypes.byref(count),None,ctypes.byref(reason))
            if code==0:return set()
            if code!=234 or not 0<needed.value<4096:raise RuntimeError('File usage enumeration failed')
            count=w.UINT(needed.value);arr=(Info*needed.value)()
            code=get(d,ctypes.byref(needed),ctypes.byref(count),arr,ctypes.byref(reason))
            if code==0:return {i.process.pid for i in arr[:count.value]}
            if code!=234:raise RuntimeError('File usage enumeration failed')
        raise RuntimeError('File usage inventory unstable')
    finally:end(d)


def prove(target,pid,output):
    target=Path(target).resolve();db=target/'backend/local_dev.sqlite3'
    if not db.is_file() or _unsafe(db.lstat()) or any(_unsafe(p.lstat()) for p in db.parents):raise ValueError('Unsafe expected DB')
    # R10 readiness executes live database queries. Repeat boundedly while the
    # operating system independently observes the listener opening this file.
    stop=threading.Event();ready=threading.Event()
    def probe():
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while not stop.is_set():
            try:
                with opener.open('http://127.0.0.1:8000/local-readiness056/',timeout=2) as response:
                    body=json.load(response)
                    if body.get('service')=='campus-walk-local' and body.get('status')=='ready':ready.set()
            except Exception:pass
            stop.wait(.1)
    t=threading.Thread(target=probe,daemon=True);t.start()
    seen=False
    try:
        deadline=time.monotonic()+12
        while time.monotonic()<deadline:
            if pid in file_users(db):seen=True
            if seen and ready.is_set():break
            time.sleep(.15)
    finally:stop.set();t.join(3)
    if not seen or not ready.is_set():raise RuntimeError('R10 listener file use/readiness not independently established; no live cutover')
    from local_install_authority_m08 import write_new
    write_new(output,{'schema':1,'target':str(target),'listener_pid':pid,'verified':True,'verified_epoch':time.time(),'method':'windows_restart_manager_and_loopback_readiness'})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--target',required=True,type=Path);p.add_argument('--pid',required=True,type=int);p.add_argument('--output',required=True,type=Path);a=p.parse_args();prove(a.target,a.pid,a.output)
