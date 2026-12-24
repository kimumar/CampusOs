"""Bounded read-only inventory and admission. Never deletes audit evidence."""
from pathlib import Path
import os,shutil,math,tempfile
from .pressure_r116 import host_memory_percent,writable_mounts
from .effective_pressure_r124 import pressure_scopes
from .database_capacity_r124 import database_free_bytes
MIB=1024*1024
MIN_FREE=64*MIB
MAX_BACKUPS=8
MAX_SCAN=2048

def inventory(folder,limit=MAX_SCAN):
    if type(limit) is not int or not 1<=limit<=MAX_SCAN:raise ValueError('Invalid scan limit')
    count=total=0;truncated=False
    if Path(folder).is_dir():
        with os.scandir(folder) as entries:
            for i,item in enumerate(entries):
                if i>=limit:truncated=True;break
                if item.is_file(follow_symlinks=False):
                    count+=1;total+=item.stat(follow_symlinks=False).st_size
    return {'files':count,'bytes':total,'truncated':truncated}

def check_capacity(free,required=0,memory_percent=None,pids_current=None,pids_limit=None,cpu_percent=None):
    if type(free) is not int or type(required) is not int or required<0 or free<MIN_FREE+required:raise ValueError('Insufficient free storage; optional work deferred')
    if memory_percent is not None and (type(memory_percent) not in (int,float) or not math.isfinite(memory_percent) or memory_percent<0 or memory_percent>=95):raise ValueError('Memory pressure or invalid measurement; optional work deferred')
    if cpu_percent is not None and (type(cpu_percent) not in (int,float) or not math.isfinite(cpu_percent) or not 0<=cpu_percent<80):raise ValueError('CPU pressure or invalid measurement; optional work deferred')
    if pids_current is not None and pids_limit is not None:
        if type(pids_current) is not int or type(pids_limit) is not int or pids_current<0 or pids_limit<1 or pids_current*100>=pids_limit*95:
            raise ValueError('Process pressure; optional work deferred')

# PSI is stall pressure, not CPU utilization. Lower-tier work is shed first;
# essential services do not call this optional admission boundary.
PROFILES={'paid_academic':(90,70,90,128*MIB),'optional':(80,50,80,256*MIB)}

def check_lane_capacity(free,memory,scopes,lane):
    """Admission only; never treat missing essential measurements as spare capacity."""
    mem_cap,cpu_cap,pids_cap,disk=PROFILES['paid_academic' if lane=='paid_academic' else 'optional']
    def percent(value,limit):
        return type(value) in (int,float) and math.isfinite(value) and 0<=value<limit
    if type(free) is not int or free<disk or not percent(memory,mem_cap):raise ValueError('Resource pressure; optional work deferred')
    if not scopes or not any(cpu is not None for _,_,_,cpu in scopes):raise ValueError('CPU pressure measurement unavailable')
    for mem,current,limit,cpu in scopes:
        if mem is not None and not percent(mem,mem_cap):raise ValueError('Effective memory pressure')
        if cpu is not None and not percent(cpu,cpu_cap):raise ValueError('CPU pressure')
        if limit is not None and (type(current) is not int or type(limit) is not int or current<0 or limit<1 or current*100>=limit*pids_cap):raise ValueError('Process pressure')


def optional_resource_check(*,lane=None):
    from django.conf import settings
    memory=host_memory_percent()
    db=settings.DATABASES.get('default',{})
    dbpath=db.get('NAME') if db.get('ENGINE','').endswith('sqlite3') else None
    if dbpath and (str(dbpath)==':memory:' or str(dbpath).startswith('file:')):dbpath=None
    paths=writable_mounts(settings.BASE_DIR,getattr(settings,'MEDIA_ROOT',None),getattr(settings,'STATIC_ROOT',None),os.environ.get('CW_STATE_DIR'),getattr(settings,'FILE_UPLOAD_TEMP_DIR',None) or tempfile.gettempdir(),dbpath)
    free=min(shutil.disk_usage(path).free for path in paths)
    if db.get('ENGINE','').endswith('postgresql'):
        free=min(free,database_free_bytes(os.environ.get('CW_DB_CAPACITY_FILE'),db.get('HOST'),db.get('NAME')))
    scopes=pressure_scopes()
    check_capacity(free,memory_percent=memory)
    for mem,current,limit,cpu in scopes:
        check_capacity(free,memory_percent=mem,pids_current=current,pids_limit=limit,cpu_percent=cpu)
    if lane is not None:check_lane_capacity(free,memory,scopes,lane)

def backup_room(path,folder):
    if Path(folder).is_symlink():raise ValueError('Backup destination must not be a symlink')
    stats=inventory(folder)
    if stats['truncated'] or stats['files']>=MAX_BACKUPS:raise ValueError('Backup retention requires owner review; no automatic evidence deletion')
    wal=Path(str(path)+'-wal')
    needed=2*(path.stat().st_size+(wal.stat().st_size if wal.is_file() else 0))
    check_capacity(shutil.disk_usage(folder).free,needed)
