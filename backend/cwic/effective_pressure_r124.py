"""Bounded current-process cgroup v2 and Windows resource admission measurements."""
import os
import re
import time
from pathlib import Path
from .pressure_r116 import pressure_avg10
from .resource_rules056 import cgroup_metrics


def _read(path, limit=65536):
    with Path(path).open(encoding='ascii') as stream:
        value=stream.read(limit+1)
    if len(value)>limit:raise ValueError('Resource inventory exceeds bound')
    return value


def _unescape(value):
    return re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),value)


def cgroup_ancestors(cgroup='/proc/self/cgroup', mountinfo='/proc/self/mountinfo'):
    """Return visible effective cgroup and ancestors, not arbitrary host root."""
    if os.name=='nt':return []
    try: membership=_read(cgroup)
    except OSError:return []
    rows=[line[3:] for line in membership.splitlines() if line.startswith('0::')]
    if not rows:return []
    if len(rows)!=1:raise ValueError('Ambiguous cgroup membership')
    member=Path(rows[0]);candidates=[]
    if not member.is_absolute() or '..' in member.parts:raise ValueError('Invalid cgroup membership')
    for line in _read(mountinfo,262144).splitlines():
        left,sep,right=line.partition(' - ')
        fields=left.split()
        if not sep or not right.startswith('cgroup2 ') or len(fields)<6:continue
        root=Path(_unescape(fields[3]));mount=Path(_unescape(fields[4]))
        if not root.is_absolute() or not mount.is_absolute():continue
        try:relative=member.relative_to(root)
        except ValueError:
            # A private cgroup namespace may expose its root as '/'. Only
            # accept a visible matching directory in the mounted hierarchy.
            if member==Path('/'):
                relative=Path('.')
            else:continue
        leaf=mount/relative
        if leaf.is_dir():candidates.append((len(root.parts),mount,leaf))
    if not candidates:raise ValueError('Effective cgroup is not visible; optional work deferred')
    _,mount,leaf=max(candidates,key=lambda c:c[0]);result=[]
    while True:
        result.append(leaf)
        if leaf==mount:return result
        if len(result)>=64 or leaf==leaf.parent:raise ValueError('Invalid cgroup hierarchy')
        leaf=leaf.parent


def windows_cpu_percent(before,after):
    """GetSystemTimes kernel includes idle; all counters in 100 ns units."""
    if any(type(x) is not int or x<0 for x in (*before,*after)) or len(before)!=3 or len(after)!=3:return None
    idle,kernel,user=(b-a for a,b in zip(before,after));total=kernel+user
    if min(idle,kernel,user)<0 or total<=0 or idle>kernel:return None
    return 100*(total-idle)/total


_windows_cache=None

def windows_cpu_sample():
    global _windows_cache
    now=time.monotonic()
    if _windows_cache is not None and 0<=now-_windows_cache[0]<5:return _windows_cache[1]
    import ctypes
    from ctypes import wintypes
    def sample():
        values=[wintypes.FILETIME() for _ in range(3)]
        if not ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(v) for v in values)):
            raise OSError('GetSystemTimes failed')
        return tuple((v.dwHighDateTime<<32)|v.dwLowDateTime for v in values)
    before=sample();time.sleep(.15);value=windows_cpu_percent(before,sample())
    if value is None:raise ValueError('Invalid Windows CPU sample; optional work deferred')
    _windows_cache=(time.monotonic(),value)
    return value


def pressure_scopes(paths=None):
    if os.name=='nt':return [(None,None,None,windows_cpu_sample())]
    paths=cgroup_ancestors() if paths is None else paths
    result=[]
    for path in paths:
        m=cgroup_metrics(path)
        for limit,current in [('memory.max','memory.current'),('pids.max','pids.current')]:
            if (path/limit).exists():
                value=_read(path/limit,4096).strip()
                if value=='max':continue
                if not value.isdecimal() or int(value)<=0:raise ValueError('Invalid effective cgroup limit')
                use=_read(path/current,4096).strip()
                if not use.isdecimal():raise ValueError('Invalid effective cgroup use')
        result.append((m['cgroup_memory_limit_percent'],m['cgroup_pids_current'],m['cgroup_pids_limit'],pressure_avg10(path/'cpu.pressure')))
    result.append((None,None,None,pressure_avg10('/proc/pressure/cpu')))
    return result
