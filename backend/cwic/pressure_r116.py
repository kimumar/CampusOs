"""Local bounded pressure measurements; no remote calls or background sampling."""
import math
import os
from pathlib import Path


def pressure_avg10(path, kind='some'):
    try:
        with Path(path).open(encoding='ascii') as stream:
            for line in stream.read(4096).splitlines():
                fields=line.split()
                if fields and fields[0]==kind:
                    values=[float(v.split('=',1)[1]) for v in fields[1:] if v.startswith('avg10=')]
                    if len(values)==1 and math.isfinite(values[0]) and 0<=values[0]<=100:
                        return values[0]
                    return None
    except (OSError,UnicodeError,ValueError,OverflowError):
        pass
    return None


def host_memory_percent(proc=Path('/proc/meminfo')):
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes
        class MemoryStatus(ctypes.Structure):
            _fields_=[('length',wintypes.DWORD),('load',wintypes.DWORD)]+[(name,ctypes.c_ulonglong) for name in ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]
        data=MemoryStatus();data.length=ctypes.sizeof(data)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)) and 0<=data.available<=data.total and data.total:
            return 100*(data.total-data.available)/data.total
        return None
    try:
        with Path(proc).open(encoding='ascii') as stream:
            values={}
            for line in stream.read(16384).splitlines():
                fields=line.split()
                if len(fields)==3 and fields[0] in ('MemTotal:','MemAvailable:') and fields[2]=='kB':
                    values[fields[0]]=int(fields[1])
        total,available=values['MemTotal:'],values['MemAvailable:']
        if 0<=available<=total and total>0:return 100*(total-available)/total
    except (OSError,ValueError,KeyError,UnicodeError):pass
    return None


def cpu_pressure(root=Path('/sys/fs/cgroup'), host=Path('/proc/pressure/cpu')):
    value=pressure_avg10(Path(root)/'cpu.pressure')
    return pressure_avg10(host) if value is None else value


def writable_mounts(base, *paths):
    """Return nearest existing parent for each intended runtime path.
    No directory creation and no filesystem traversal beyond its ancestors.
    """
    result=[]
    for item in (base,*paths):
        if not item:continue
        path=Path(item).expanduser().resolve()
        while not path.exists():
            if path==path.parent:raise OSError('No existing runtime path ancestor')
            path=path.parent
        if not path.is_dir():path=path.parent
        if path not in result:result.append(path)
    return result


def available_queue_slots(active, requested, ceiling=500):
    if any(type(v) is not int for v in (active,requested,ceiling)) or active<0 or requested<1 or ceiling<1:
        raise ValueError('Invalid queue bounds')
    return max(0,min(requested,ceiling-active))
