"""Optional accepted host containment for the existing single Ollama runtime.

Linux cgroup v2, fixed dedicated service, root-controlled review, no new service
or permanent worker. A transient guard owns already-open kernel control FDs and
an application-only control socket. Deadline/EOF/abort kills the contained tree;
only kernel populated=0 is stop evidence. Missing capability keeps R220 fallback.
This is source capability, not host acceptance or a production activation path.
"""
import functools
import hashlib
import json
import math
import os
from pathlib import Path
import re
import select
import socket
import stat
import subprocess
import sys
import time

CGROUP = '/system.slice/campuswalk-ollama.service'
ROOT = Path('/sys/fs/cgroup')
MAX_WORKFLOW = 120
MAX_RECORD = 4096
MAX_CONTROL = 128
REVIEW_FIELDS = {'schema','owner_reviewed','m47b_reviewed','m47c_reviewed',
    'exclusive_tree_reviewed','no_escape_reviewed','restart_fenced_reviewed',
    'host_identity','boot_id','cgroup_inode','daemon_pid','daemon_start_ticks',
    'runtime_sha256','runtime_version','model_digest','acceptance_sha256',
    'calibration_sha256','release_commit','expires_at','stop_margin_seconds'}


class BoundaryError(ValueError):
    pass


class PeerPending(BoundaryError):
    pass


def review_valid(record, policy, calibration_sha, host, boot, now):
    """No client data, no arbitrary target path, no activation by estimates."""
    try:
        from datetime import datetime
        if type(record) is not dict or set(record)!=REVIEW_FIELDS or type(record['schema']) is not int or record['schema']!=1:
            return False
        if any(record[k] is not True for k in ('owner_reviewed','m47b_reviewed','m47c_reviewed','exclusive_tree_reviewed','no_escape_reviewed','restart_fenced_reviewed')):
            return False
        if any(record[k]!=policy[p] for k,p in (('model_digest','digest'),('acceptance_sha256','evidence_sha256'),('runtime_version','runtime_version'),('release_commit','release_commit'))):
            return False
        if record['runtime_sha256']!=policy['runtime_sha256']:return False
        if record['calibration_sha256']!=calibration_sha or record['host_identity']!=host or record['boot_id']!=boot:
            return False
        if any(type(record[k]) is not int or record[k]<=0 for k in ('cgroup_inode','daemon_pid','daemon_start_ticks')) or record['daemon_pid']<=1:
            return False
        if not all(isinstance(record[k],str) and re.fullmatch(r'[a-f0-9]{64}',record[k]) for k in ('runtime_sha256','calibration_sha256')):
            return False
        if type(record['stop_margin_seconds']) is not int or not 1<=record['stop_margin_seconds']<=10:
            return False
        expiry=datetime.fromisoformat(record['expires_at'].replace('Z','+00:00'))
        return now<expiry<=datetime.fromisoformat(policy['expires_at'].replace('Z','+00:00'))
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return False


def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise BoundaryError('Duplicate containment evidence field')
        result[k]=v
    return result


def _small(path, limit=16384):
    with open(path,'rb') as stream:
        data=stream.read(limit+1)
    if not data or len(data)>limit:raise BoundaryError('Invalid kernel evidence size')
    return data.decode('ascii')


def _membership(pid):
    return _small(f'/proc/{pid}/cgroup').strip()


def _start_ticks(pid):
    # comm may contain spaces and parentheses; starttime is field 22.
    return int(_small(f'/proc/{pid}/stat').rsplit(')',1)[1].split()[19])


@functools.lru_cache(maxsize=4)
def _runtime_hash(pid,start,device,inode,size,mtime,ctime):
    with open(f'/proc/{pid}/exe','rb') as stream:
        st=os.fstat(stream.fileno())
        if (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)!=(device,inode,size,mtime,ctime) or _start_ticks(pid)!=start:
            raise BoundaryError('Runtime executable identity changed')
        return hashlib.file_digest(stream,'sha256').hexdigest()


def _verify_daemon(record):
    pid=record['daemon_pid'];start=record['daemon_start_ticks']
    if _start_ticks(pid)!=start or _membership(pid)!='0::'+CGROUP:
        raise BoundaryError('Approved daemon identity changed')
    fields=dict(line.split(':',1) for line in _small(f'/proc/{pid}/status').splitlines() if ':' in line)
    if any(int(x)==0 for x in fields['Uid'].split()) or any(int(fields[k].strip(),16)!=0 for k in ('CapInh','CapPrm','CapEff','CapAmb')):
        raise BoundaryError('Privileged runtime cannot use bounded mode')
    st=os.stat(f'/proc/{pid}/exe')
    if not stat.S_ISREG(st.st_mode) or _runtime_hash(pid,start,st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)!=record['runtime_sha256']:
        raise BoundaryError('Runtime executable hash mismatch')
    # Must be possible to verify the exact TCP peer without elevated privileges.
    if not os.access(f'/proc/{pid}/fd',os.R_OK|os.X_OK):raise BoundaryError('Runtime peer identity unavailable')


def _open_kernel_group(record):
    if sys.platform!='linux' or os.geteuid()==0 or not hasattr(os,'O_NOFOLLOW') or not hasattr(os,'pread'):
        raise BoundaryError('Supported unprivileged Linux host required')
    mounts=_small('/proc/self/mountinfo',262144).splitlines()
    if not any(line.split(' - ',1)[0].split()[4]=='/sys/fs/cgroup' and line.split(' - ',1)[1].split()[0]=='cgroup2' for line in mounts if ' - ' in line):
        raise BoundaryError('Kernel cgroup v2 mount required')
    # Fixed dedicated group, never an arbitrary user/owner supplied path. Each
    # directory is opened relative to the preceding pinned descriptor.
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    fd=os.open(ROOT,flags);kill=events=None
    try:
        device=os.fstat(fd).st_dev
        for component in CGROUP.strip('/').split('/'):
            new=os.open(component,flags,dir_fd=fd);os.close(fd);fd=new
            st=os.fstat(fd)
            if st.st_dev!=device or st.st_uid!=0 or st.st_mode&0o022:
                raise BoundaryError('Cgroup directory is not protected')
        if os.fstat(fd).st_ino!=record['cgroup_inode'] or _membership('self').split('::',1)[-1].startswith(CGROUP):
            raise BoundaryError('Cgroup identity mismatch or application inside model group')
        if os.access(ROOT/CGROUP.lstrip('/')/'cgroup.procs',os.W_OK):
            raise BoundaryError('Application must not control cgroup membership')
        _verify_daemon(record)
        kill=os.open('cgroup.kill',os.O_WRONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
        events=os.open('cgroup.events',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=fd)
        if any(os.fstat(x).st_dev!=device or not stat.S_ISREG(os.fstat(x).st_mode) for x in (kill,events)) or not populated(events):
            raise BoundaryError('Live kernel process-tree control required')
        return kill,events
    except BaseException:
        for x in (kill,events):
            if x is not None:os.close(x)
        raise
    finally:os.close(fd)


def _read_runtime_review(policy,calibration_sha,host,now):
    from . import release_gate056 as release
    release.trusted_directory(release.APPROVAL_DIR)
    raw=release.trusted_read(release.APPROVAL_DIR/'model-adaptive-runtime.json',MAX_RECORD)
    record=json.loads(raw,object_pairs_hook=_unique)
    if not review_valid(record,policy,calibration_sha,host,_small('/proc/sys/kernel/random/boot_id').strip(),now):
        raise BoundaryError('Invalid runtime containment evidence')
    return record,hashlib.sha256(raw).hexdigest()


def runtime_review_current(policy,runtime_id,calibration_sha,now):
    try:
        from .host_supervision_m17 import host_identity
        _,identity=_read_runtime_review(policy,calibration_sha,host_identity(),now)
        return identity==runtime_id
    except (OSError,ValueError,RuntimeError,TypeError,KeyError,AttributeError,ImportError,OverflowError):return False


def approved_runtime(policy):
    """A capability is unavailable until protected calibration AND host review exist."""
    if not isinstance(policy,dict) or not policy.get('release_commit') or sys.platform!='linux':return None
    try:
        from django.utils import timezone
        from .inference_budget_r158 import _protected_adaptive_record
        from .adaptive_compute_rules_m35a import calibrated_seconds,PROFILES
        now=timezone.now();calibration,identity,host=_protected_adaptive_record(policy,now)
        if identity is None or any(calibrated_seconds(p,calibration,policy,host,now) is None for p in PROFILES):return None
        record,runtime_id=_read_runtime_review(policy,identity,host,now)
        kill,events=_open_kernel_group(record)
        return RuntimeBoundary(record,runtime_id,kill,events)
    except (OSError,ValueError,RuntimeError,TypeError,KeyError,AttributeError,ImportError,OverflowError):return None


def populated(fd):
    data=os.pread(fd,4096,0).decode('ascii')
    rows=[line.split() for line in data.splitlines() if line.startswith('populated ')]
    if rows==[['populated','0']]:return False
    if rows==[['populated','1']]:return True
    raise BoundaryError('Kernel termination state unavailable')


def _stop_tree(kill,events,until):
    """No kill-by-PID, shell, process enumeration or path lookup at stop time."""
    try:
        if populated(events):
            if os.write(kill,b'1')!=1:return False
        while True:
            if not populated(events):return True
            remaining=until-time.monotonic()
            if remaining<=0:return False
            time.sleep(min(.025,remaining))
    except (OSError,ValueError,UnicodeError):return False


def _send(sock,data):
    # SOCK_SEQPACKET makes control commands atomic and bounded, not a stream.
    if len(data)>MAX_CONTROL or sock.send(data)!=len(data):raise BoundaryError('Guard control unavailable')


def _recv(sock,timeout):
    if not select.select([sock],[],[],max(0,timeout))[0]:return None
    data=sock.recv(MAX_CONTROL+1)
    if len(data)>MAX_CONTROL:raise BoundaryError('Oversized guard control')
    return data


def guard_loop(sock,kill,events,started,held,margin):
    """Independent finite-lifetime process. Parent death/EOF and bad commands
    stop the exact pinned tree; only explicit clean completion disarms it.
    Extend messages arrive only AFTER the durable reservation commits.
    """
    end=started+held;hard=started+MAX_WORKFLOW
    try:
        if not (math.isfinite(started) and type(held) is int and type(margin) is int and 1<=margin<held<=MAX_WORKFLOW):raise BoundaryError('Invalid guard bounds')
        if time.monotonic()>=end-margin:raise BoundaryError('Reservation too late')
        _send(sock,b'ready')
        for _ in range(MAX_WORKFLOW+1):
            wait=end-margin-time.monotonic()
            if wait<=0:break
            command=_recv(sock,wait)
            if not command or time.monotonic()>=end-margin:break
            if command==b'finish':
                _send(sock,b'finished');return 0
            if command==b'abort':break
            if not command.startswith(b'extend '):break
            raw=command[7:]
            if not raw.isdigit() or len(raw)>3:break
            new=started+int(raw)
            if not end<new<=hard:break
            end=new;_send(sock,b'extended')
    except (OSError,ValueError,OverflowError):pass
    # Do not pretend a timeout is proof. Poll the kernel after issuing its
    # tree-wide atomic kill. On an overrun keep the durable fence/charge.
    confirmed=_stop_tree(kill,events,time.monotonic()+margin)
    try:_send(sock,b'stopped' if confirmed else b'uncertain')
    except (OSError,ValueError):pass
    return 0 if confirmed else 2


class RuntimeBoundary:
    def __init__(self,record,identity,kill,events):
        self.record=record;self.identity=identity;self.kill=kill;self.events=events
        self.margin=record['stop_margin_seconds'];self.arm_failure='unstarted'
    def check_authority(self,policy):
        from django.utils import timezone
        from .inference_budget_r158 import _protected_adaptive_record
        from .adaptive_compute_rules_m35a import calibrated_seconds,PROFILES
        now=timezone.now();calibration,identity,host=_protected_adaptive_record(policy,now)
        if not runtime_review_current(policy,self.identity,identity,now) or any(calibrated_seconds(p,calibration,policy,host,now) is None for p in PROFILES):
            raise BoundaryError('Runtime containment authority changed')
    def matches(self,evidence,profile):
        return evidence==self.record['calibration_sha256'] and type(profile) is int and self.margin+2<profile<MAX_WORKFLOW
    def verify_peer(self,sock):
        """Pin actual established server socket, not just a listener PID."""
        _verify_daemon(self.record)
        local,remote=sock.getsockname(),sock.getpeername()
        if local[0]!='127.0.0.1' or remote!=('127.0.0.1',11434):raise BoundaryError('Unexpected runtime connection')
        server=f'0100007F:{11434:04X}';client=f'0100007F:{local[1]:04X}'
        matches=[]
        with open('/proc/net/tcp','r',encoding='ascii') as table:
            for i,line in enumerate(table):
                if i>65536:raise BoundaryError('Kernel socket table exceeds bound')
                row=line.split()
                if len(row)>=10 and row[1]==server and row[2]==client and row[3]=='01':matches.append(row[9])
        if len(matches)!=1 or not matches[0].isdigit() or matches[0]=='0':raise PeerPending('Exact runtime connection owner unavailable')
        fdpath=f"/proc/{self.record['daemon_pid']}/fd";target=f'socket:[{matches[0]}]'
        with os.scandir(fdpath) as entries:
            for i,entry in enumerate(entries):
                if i>4096:break
                try:
                    if os.readlink(entry.path)==target:
                        _verify_daemon(self.record);return
                except FileNotFoundError:continue
        raise PeerPending('Connection is not owned by the contained runtime')
    def arm(self,started,held):
        return DeadlineGuard(self,started,held)
    def close(self):
        for name in ('kill','events'):
            fd=getattr(self,name,None)
            if fd is not None:
                os.close(fd);setattr(self,name,None)


class DeadlineGuard:
    def __init__(self,runtime,started,held):
        self.runtime=runtime;self.started=started;self.held=held;self.margin=runtime.margin
        self.result=None;self.child=None;self.sock=None
        if not self.margin<held<=MAX_WORKFLOW or time.monotonic()>=started+held-self.margin:raise BoundaryError('Insufficient funded runtime window')
        parent,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        self.sock=parent;parent.setblocking(False)
        try:
            # Independent process survives a Django process crash just long
            # enough to stop its authorized runtime. No app/DB secrets or FDs.
            self.child=subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--guard',str(child.fileno()),str(runtime.kill),str(runtime.events),repr(started),str(held),str(self.margin)],pass_fds=(child.fileno(),runtime.kill,runtime.events),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env={'LC_ALL':'C'},close_fds=True,start_new_session=True)
        except BaseException:
            parent.close();raise
        finally:child.close()
        runtime.arm_failure='uncertain'
        try:
            if _recv(parent,min(4,max(0,started+held-self.margin-time.monotonic())))!=b'ready':raise BoundaryError('Runtime guard not armed')
            self.check()
        except BaseException:
            runtime.arm_failure=self.finish(False);raise
    def check(self):
        if self.result is not None or self.child.poll() is not None or time.monotonic()>=self.started+self.held-self.margin:
            raise BoundaryError('Funded runtime boundary reached')
        # A stop result may be queued before the guard process exits.
        if select.select([self.sock],[],[],0)[0]:raise BoundaryError('Runtime guard stopped')
    def extend(self,held):
        self.check()
        if type(held) is not int or not self.held<held<=MAX_WORKFLOW:raise BoundaryError('Invalid runtime extension')
        _send(self.sock,b'extend '+str(held).encode('ascii'))
        if _recv(self.sock,min(1,max(0,self.started+self.held-self.margin-time.monotonic())))!=b'extended':raise BoundaryError('Runtime extension not acknowledged')
        self.held=held;self.check()
    def verify_peer(self,sock):
        # A freshly established TCP connection may not yet be accepted by
        # the daemon. Retry only this kernel observation, before any POST.
        end=time.monotonic()+.25
        while True:
            self.check()
            try:self.runtime.verify_peer(sock);break
            except PeerPending:
                if time.monotonic()>=end:raise
                time.sleep(.01)
        self.check()
    def finish(self,clean):
        if self.result is not None:return self.result
        result=None
        try:
            # Even if the child already timed out, read its actual result.
            if self.child.poll() is None:
                try:_send(self.sock,b'finish' if clean else b'abort')
                except (OSError,ValueError):pass
            result=_recv(self.sock,self.margin+1)
        except (OSError,ValueError):pass
        finally:self.sock.close()
        try:self.child.wait(timeout=self.margin+1)
        except subprocess.TimeoutExpired:
            # Stop the tree before killing only our transient guard process.
            # Never mistake termination of the guard for termination of Ollama.
            stopped=_stop_tree(self.runtime.kill,self.runtime.events,time.monotonic()+self.margin)
            self.child.kill()
            try:self.child.wait(timeout=1)
            except subprocess.TimeoutExpired:stopped=False
            self.result='stopped' if stopped else 'uncertain';return self.result
        if clean and result==b'finished' and self.child.returncode==0:
            self.result='finished';return self.result
        # Kernel evidence is independently re-read by the application. A lost
        # guard/pipe is not a terminal receipt; attempt the exact same stop.
        try:stopped=not populated(self.runtime.events)
        except (OSError,ValueError):stopped=False
        if not stopped:stopped=_stop_tree(self.runtime.kill,self.runtime.events,time.monotonic()+self.margin)
        self.result='stopped' if stopped else 'uncertain';return self.result


if __name__=='__main__':
    if len(sys.argv)!=8 or sys.argv[1]!='--guard':raise SystemExit(2)
    try:
        control,kill,events=map(int,sys.argv[2:5]);started=float(sys.argv[5]);held=int(sys.argv[6]);margin=int(sys.argv[7])
        with socket.socket(fileno=control) as sock:
            sock.setblocking(False)
            raise SystemExit(guard_loop(sock,kill,events,started,held,margin))
    except (OSError,ValueError,OverflowError):raise SystemExit(2)
