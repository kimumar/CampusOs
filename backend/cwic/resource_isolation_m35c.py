"""Fail-closed source capability for the existing dedicated model service.

No process is launched, reconfigured or killed here. M35A owns termination.
Only root-reviewed, live, bounded Linux resources can authorize production
transport; unsupported hosts keep the existing disabled/staging path. These
checks do not constitute native host qualification or model activation.
"""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
from . import runtime_boundary_m35a as boundary

MIB=1024*1024
SERVICE='campuswalk-ollama.service'
REVIEW_FIELDS={'schema','owner_reviewed','m47b_reviewed','m47c_reviewed',
    'kernel_enforcement_reviewed','egress_reviewed','disk_isolation_reviewed',
    'host_identity','boot_id','cgroup_inode','daemon_pid','daemon_start_ticks',
    'runtime_sha256','runtime_version','model_digest','acceptance_sha256',
    'release_commit','expires_at','io_devices'}
SERVICE_FIELDS=('MainPID','ControlGroup','ProtectSystem','ProtectHome','NoNewPrivileges',
    'Restart','IPAddressAllow','IPAddressDeny','StandardOutput','StandardError',
    'ProtectKernelTunables','ProtectControlGroups','RestrictNamespaces')
TMP_LIMIT=64*MIB
IO_LIMITS={'rbps':64*MIB,'wbps':16*MIB,'riops':512,'wiops':256}

class IsolationDenied(ValueError):pass


def reviewed(record,policy,host,boot,now):
    from datetime import datetime
    try:
        if type(record) is not dict or set(record)!=REVIEW_FIELDS or type(record['schema']) is not int or record['schema']!=1:return False
        if any(record[k] is not True for k in ('owner_reviewed','m47b_reviewed','m47c_reviewed','kernel_enforcement_reviewed','egress_reviewed','disk_isolation_reviewed')):return False
        if record['host_identity']!=host or record['boot_id']!=boot:return False
        if any(record[k]!=policy[v] for k,v in (('runtime_sha256','runtime_sha256'),('runtime_version','runtime_version'),('model_digest','digest'),('acceptance_sha256','evidence_sha256'),('release_commit','release_commit'))):return False
        if any(type(record[k]) is not int or record[k]<=0 for k in ('daemon_pid','daemon_start_ticks','cgroup_inode')) or record['daemon_pid']<=1:return False
        devices=record['io_devices']
        if type(devices) is not list or not 1<=len(devices)<=16 or any(type(d) is not str or not re.fullmatch(r'[0-9]{1,8}:[0-9]{1,8}',d) for d in devices) or len(set(devices))!=len(devices):return False
        expiry=datetime.fromisoformat(record['expires_at'].replace('Z','+00:00'))
        return now<expiry<=datetime.fromisoformat(policy['expires_at'].replace('Z','+00:00'))
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):return False


def _positive(text):
    if type(text) is not str or not text.isascii() or not text.isdecimal() or len(text)>20 or int(text)<=0:raise IsolationDenied('Finite resource cap required')
    return int(text)


def check_kernel(values,devices,host_memory,host_cpus,configured_memory):
    """Validate actual cgroup controller values, not declared model settings."""
    if any(type(x) is not int or x<=0 for x in (host_memory,host_cpus,configured_memory)):raise IsolationDenied('Host headroom unknown')
    mem=_positive(values['memory.max']);high=_positive(values['memory.high'])
    if not high<mem<=min(4096*MIB,configured_memory,host_memory-1024*MIB) or values['memory.swap.max']!='0':raise IsolationDenied('Memory isolation unavailable')
    cpu=values['cpu.max'].split()
    if len(cpu)!=2:raise IsolationDenied('CPU isolation unavailable')
    quota,period=map(_positive,cpu)
    if not 1000<=period<=1000000 or quota>period or host_cpus<2:raise IsolationDenied('Essential CPU headroom unavailable')
    if _positive(values['pids.max'])>128:raise IsolationDenied('Process isolation unavailable')
    rows={}
    for line in values['io.max'].splitlines():
        parts=line.split()
        if not parts or parts[0] in rows or len(parts)!=5:raise IsolationDenied('Invalid disk IO limit')
        fields={}
        for pair in parts[1:]:
            key,sep,value=pair.partition('=')
            if not sep or key in fields or key not in IO_LIMITS:raise IsolationDenied('Invalid disk IO cap')
            fields[key]=_positive(value)
        if set(fields)!=set(IO_LIMITS) or any(fields[k]>cap for k,cap in IO_LIMITS.items()):raise IsolationDenied('Unbounded disk IO')
        rows[parts[0]]=fields
    if not devices or set(rows)!=set(devices):raise IsolationDenied('Reviewed backing-device limits unavailable')
    return {'memory_max_bytes':mem,'cpu_quota_milli':quota*1000//period,'pids_max':_positive(values['pids.max']),'io_devices':len(rows)}


def service_valid(values,pid):
    try:
        if type(values) is not dict or set(values)!=set(SERVICE_FIELDS) or values['MainPID']!=str(pid) or values['ControlGroup']!=boundary.CGROUP:return False
        if any(values[k]!=v for k,v in {'ProtectSystem':'strict','ProtectHome':'read-only','NoNewPrivileges':'yes','Restart':'no','StandardOutput':'null','StandardError':'null','ProtectKernelTunables':'yes','ProtectControlGroups':'yes','RestrictNamespaces':'yes'}.items()):return False
        def networks(raw):return {ipaddress.ip_network(x,strict=False) for x in raw.split()}
        return networks(values['IPAddressDeny'])==networks('0.0.0.0/0 ::/0') and networks(values['IPAddressAllow'])==networks('127.0.0.0/8 ::1/128')
    except (ValueError,TypeError,KeyError,AttributeError):return False


def _service(pid):
    # Fixed systemd unit and properties; no user paths, shell or environment data.
    from .bounded_process_r124 import capture
    raw=capture(['/usr/bin/systemctl','show','--no-pager','--property='+','.join(SERVICE_FIELDS),SERVICE],cwd='/',env={'LC_ALL':'C','PATH':'/usr/bin:/bin'},cap=16384,timeout=2)
    values={}
    for row in raw.decode('ascii').splitlines():
        key,sep,value=row.partition('=')
        if not sep or key in values:raise IsolationDenied('Invalid service properties')
        values[key]=value
    if not service_valid(values,pid):raise IsolationDenied('Runtime filesystem or network confinement unavailable')


def _mount_limits(raw):
    """Require read-only persistent mounts and bounded private scratch space."""
    required={'/tmp','/var/tmp','/dev/shm'};seen=set();root=False
    for line in raw.splitlines():
        left,sep,right=line.partition(' - ');a=left.split();b=right.split()
        if not sep or len(a)<6 or len(b)!=3:raise IsolationDenied('Invalid runtime mount evidence')
        mount=a[4];opts=set(a[5].split(','));kind=b[0];superopts=b[2].split(',')
        if mount=='/':
            if 'ro' not in opts:raise IsolationDenied('Runtime root must be read-only')
            root=True
        if mount in required:
            sizes=[x[5:] for x in superopts if x.startswith('size=')]
            if kind!='tmpfs' or 'rw' not in opts or len(sizes)!=1:raise IsolationDenied('Bounded scratch mount required')
            match=re.fullmatch(r'([0-9]{1,12})([kKmM]?)',sizes[0])
            if not match or not 0<int(match[1])*{'':1,'k':1024,'m':MIB}[match[2].lower()]<=TMP_LIMIT:raise IsolationDenied('Scratch storage exceeds limit')
            if not {'nosuid','nodev','noexec'}<=opts:raise IsolationDenied('Scratch mount not protected')
            seen.add(mount)
        elif 'rw' in opts and kind not in ('tmpfs','devtmpfs','devpts','proc','mqueue'):
            raise IsolationDenied('Writable persistent runtime mount')
    if not root or seen!=required:raise IsolationDenied('Runtime scratch isolation unavailable')


def _read_group(record,configured_memory):
    if sys.platform!='linux' or os.geteuid()==0 or not hasattr(os,'O_NOFOLLOW'):raise IsolationDenied('Unprivileged Linux cgroup v2 required')
    # Open only the fixed kernel path, no symlink or caller-selected cgroup.
    mounts=boundary._small('/proc/self/mountinfo',262144)
    if not any(x.split(' - ',1)[0].split()[4]=='/sys/fs/cgroup' and x.split(' - ',1)[1].split()[0]=='cgroup2' for x in mounts.splitlines() if ' - ' in x):raise IsolationDenied('Kernel cgroup mount unavailable')
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    fd=os.open(boundary.ROOT,flags)
    try:
        device=os.fstat(fd).st_dev
        for part in boundary.CGROUP.strip('/').split('/'):
            new=os.open(part,flags,dir_fd=fd);os.close(fd);fd=new
            st=os.fstat(fd)
            if st.st_uid!=0 or st.st_mode&0o022 or st.st_dev!=device:raise IsolationDenied('Unprotected model cgroup')
        if os.fstat(fd).st_ino!=record['cgroup_inode'] or boundary._membership('self').split('::',1)[-1].startswith(boundary.CGROUP):raise IsolationDenied('Model and application resource isolation unavailable')
        if os.access(boundary.ROOT/boundary.CGROUP.lstrip('/')/'cgroup.procs',os.W_OK):raise IsolationDenied('Application may not modify cgroup membership')
        values={}
        for name in ('memory.max','memory.high','memory.swap.max','cpu.max','pids.max','io.max'):
            leaf=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
            with os.fdopen(leaf,'rb') as stream:
                st=os.fstat(stream.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_dev!=device or st.st_uid!=0 or st.st_mode&0o022:raise IsolationDenied('Unprotected kernel controller')
                data=stream.read(16385)
                if len(data)>16384:raise IsolationDenied('Resource controller exceeds bound')
                values[name]=data.decode('ascii').strip()
        host_memory=os.sysconf('SC_PHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')
        host_cpus=len(os.sched_getaffinity(0))
        return check_kernel(values,record['io_devices'],host_memory,host_cpus,configured_memory)
    finally:os.close(fd)


def _review(policy):
    from django.utils import timezone
    from . import release_gate056 as release
    from .host_supervision_m17 import host_identity
    release.trusted_directory(release.APPROVAL_DIR)
    raw=release.trusted_read(release.APPROVAL_DIR/'model-resource-isolation.json',4096)
    record=json.loads(raw,object_pairs_hook=boundary._unique)
    if not reviewed(record,policy,host_identity(),boundary._small('/proc/sys/kernel/random/boot_id').strip(),timezone.now()):raise IsolationDenied('Current reviewed host resource isolation required')
    return record,hashlib.sha256(raw).hexdigest()


class Isolation:
    def __init__(self,policy):
        self.policy=policy
        self.record,self.identity=_review(policy)
        self.check()
        _service(self.record['daemon_pid'])
        _mount_limits(boundary._small(f"/proc/{self.record['daemon_pid']}/mountinfo",262144))
    def check(self):
        from accounts.ai_transition_r177 import current
        record,identity=_review(self.policy)
        if identity!=self.identity:raise IsolationDenied('Resource isolation review changed')
        boundary._verify_daemon(record)
        return _read_group(record,current()[1]['memory_mib']*MIB)
    def verify_peer(self,sock):
        # M35A already implements exact peer-to-daemon binding. Use it for
        # fixed fallback workflows too, without granting a termination lease.
        end=time.monotonic()+.25
        while True:
            try:boundary.RuntimeBoundary.verify_peer(self,sock);break
            except boundary.PeerPending:
                if time.monotonic()>=end:raise
                time.sleep(.01)
        self.check()


def require_isolation(policy):
    try:return Isolation(policy)
    except (OSError,ValueError,RuntimeError,TypeError,KeyError,AttributeError,OverflowError,ImportError,subprocess.SubprocessError):
        raise IsolationDenied('Reviewed model resource isolation unavailable') from None
