"""Offline local SQLite/source transaction primitive for M01.

Not a live installer: requires an independently verified, continuously held
writer-quiescence guard supplied by a future Windows orchestrator. No CLI or
production enable switch. The caller must retain the guard on any exception
until recovery succeeds. Test using disposable source and database fixtures.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import tempfile
import traceback
import sys
from contextlib import closing
from pathlib import Path
from verify_target05612 import validate_manifest, verify, _unsafe, _no_duplicate_pairs, _stable_digest
from rehearse_m01_migration import integrity, snapshot, approved_price_projection, require_preserved_snapshot


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest() if hasattr(hashlib,'file_digest') else hashlib.sha256(f.read()).hexdigest()


def atomic_bytes(path, data):
    path=Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(data);f.flush();os.fsync(f.fileno())
            f.close();os.replace(tmp,path)
        finally:
            if tmp.exists():tmp.unlink()


def atomic_copy(src,dst):
    dst=Path(dst);dst.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=dst.parent);os.close(fd);tmp=Path(name)
    try:
        with Path(src).open('rb') as f,tmp.open('wb') as out:
            shutil.copyfileobj(f,out);out.flush();os.fsync(out.fileno())
        os.replace(tmp,dst)
    finally:
        if tmp.exists():tmp.unlink()


def require_directory_chain(path):
    """Reject linked/reparse root components before resolving an identity."""
    path = Path(path).absolute()
    for component in (*reversed(path.parents), path):
        try: info = component.lstat()
        except FileNotFoundError: continue
        if _unsafe(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError('Unsafe transaction directory')
    return path.resolve()


def safe_path(root,name):
    require_directory_chain(root)
    validate_manifest({name:'0'*64})
    cur=root
    for part in name.split('/'):
        cur=cur/part
        if cur.exists() or cur.is_symlink():
            if _unsafe(cur.lstat()):raise ValueError('Unsafe target path')
    return cur


def check_db(path):
    if not path.is_file() or _unsafe(path.lstat()):raise ValueError('Expected regular SQLite database')
    for suffix in ('-wal','-shm','-journal'):
        if Path(str(path)+suffix).exists() or Path(str(path)+suffix).is_symlink():raise RuntimeError('SQLite sidecar exists; database is not safe to replace')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as conn:integrity(conn)


def verify_exact(root,manifest,*,strict_inventory=False,runtime_files=()):
    if not verify(root,manifest,strict_inventory=strict_inventory,runtime_files=runtime_files)['expected_paths_match']:raise RuntimeError('Source fingerprint verification failed')


def same_existing_directory(observed, expected):
    try:
        a,b=Path(observed),Path(expected)
        return a.is_absolute() and b.is_absolute() and a.is_dir() and b.is_dir() and os.path.samefile(a,b)
    except (OSError,ValueError,TypeError):
        return False


class OfflineTransaction:
    def __init__(self,target,package,backup,db_relative,base,candidate,guard,locked_db=None):
        self.target,self.package,self.backup=map(require_directory_chain,(target,package,backup))
        roots=(self.target,self.package,self.backup)
        if any(a==b or a in b.parents or b in a.parents for i,a in enumerate(roots) for b in roots[i+1:]):raise ValueError('Separate non-overlapping transaction locations required')
        self.base=validate_manifest(base);self.candidate=validate_manifest(candidate)
        if not set(base)<=set(candidate):raise ValueError('Source deletion is not supported')
        self.db=safe_path(self.target,db_relative);self.db_relative=db_relative
        if db_relative in candidate:raise ValueError('Database must not be in source manifest')
        self.changed=sorted(n for n,h in candidate.items() if base.get(n)!=h)
        self.guard=guard;self.locked_db=locked_db
        if locked_db is not None and locked_db.path!=self.db.resolve():raise ValueError('Locked database identity mismatch')
        self.journal=self.backup/'transaction.json'

    def quiescent(self):
        if self.guard() is not True:raise RuntimeError('Writer quiescence not established')
        for root in (self.target,self.package,self.backup):require_directory_chain(root)
        if self.locked_db is not None:self.locked_db.check()

    def db_check(self):
        if self.locked_db is None:check_db(self.db)
        else:self.locked_db.check()

    def db_hash(self):
        return sha(self.db) if self.locked_db is None else self.locked_db.digest()

    def db_snapshot(self, *, approved_m09_price=False):
        if self.locked_db is None:return snapshot(self.db,approved_m09_price=approved_m09_price)
        return self.locked_db.snapshot(approved_m09_price=True) if approved_m09_price else self.locked_db.snapshot()

    def db_copy(self,destination):
        if self.locked_db is None:atomic_copy(self.db,destination)
        else:self.locked_db.copy_to(destination)

    def db_replace(self,source,expected):
        if self.locked_db is None:atomic_copy(source,self.db)
        else:self.locked_db.replace_from(source,expected)

    def save(self,state):
        atomic_bytes(safe_path(self.backup,'transaction.json'),json.dumps(state,sort_keys=True,indent=2).encode())

    def load(self):
        state=json.loads(safe_path(self.backup,'transaction.json').read_text(),object_pairs_hook=_no_duplicate_pairs)
        if not same_existing_directory(state.get('target'),self.target) or state.get('database')!=self.db_relative or state.get('base')!=self.base or state.get('candidate')!=self.candidate:raise RuntimeError('Recovery manifest identity mismatch')
        if state.get('guard_fingerprints') != getattr(self.guard,'fingerprints',None):raise RuntimeError('Recovery maintenance identity mismatch')
        return state

    def verify_target(self,manifest):
        verify_exact(self.target,manifest,strict_inventory=getattr(self.guard,"strict_inventory",False),runtime_files=(self.db_relative,))

    def progress(self,phase,index,total):
        # Preserve every existing guard call; progress is observational only.
        if index==1 or index==total or index%10==0:
            print(f'Campus Walk {phase}: {index}/{total} source paths',file=sys.stderr,flush=True)

    def prepare(self,staged_db):
        self.quiescent();self.verify_target(self.base);verify_exact(self.package,self.candidate)
        self.db_check();staged_db=Path(staged_db).resolve();check_db(staged_db)
        if staged_db==self.db:raise ValueError('Migration must use a separate staged database')
        for n in self.changed:
            if n not in self.base and safe_path(self.target,n).exists():raise RuntimeError('Addition collision')
        old=self.db_snapshot()
        approved=approved_price_projection(self.package)
        expected=self.db_snapshot(approved_m09_price=True) if approved else old
        require_preserved_snapshot(staged_db,expected,context='Staged migration changed existing records outside approved projection')
        self.quiescent()
        self.backup.mkdir(parents=True,exist_ok=False)
        self.db_copy(self.backup/'original.sqlite3');atomic_copy(staged_db,self.backup/'migrated.sqlite3')
        for i,n in enumerate(self.changed,1):
            self.progress('backing up',i,len(self.changed))
            if n in self.base:atomic_copy(safe_path(self.target,n),self.backup/'files'/n)
        self.quiescent();self.verify_backups({'original':sha(self.backup/'original.sqlite3'),'migrated':sha(self.backup/'migrated.sqlite3')})
        if snapshot(self.backup/'original.sqlite3')!=old:raise RuntimeError('Original backup data changed during preparation')
        if snapshot(self.backup/'original.sqlite3',approved_m09_price=approved)!=expected:raise RuntimeError('Original backup expected projection changed')
        require_preserved_snapshot(self.backup/'migrated.sqlite3',expected,context='Migrated backup data changed during preparation')
        state={'phase':'prepared','target':str(self.target),'database':self.db_relative,'base':self.base,'candidate':self.candidate,'original':sha(self.backup/'original.sqlite3'),'migrated':sha(self.backup/'migrated.sqlite3')}
        if getattr(self.guard,'fingerprints',None) is not None:state['guard_fingerprints']=self.guard.fingerprints.copy()
        self.save(state);self.quiescent()
        if self.db_hash()!=state['original']:raise RuntimeError('Database changed during backup')
        return state

    def verify_backups(self,state):
        for name,key in [('original.sqlite3','original'),('migrated.sqlite3','migrated')]:
            path=safe_path(self.backup,name)
            check_db(path)
            if _stable_digest(self.backup,name)!=state[key]:raise RuntimeError('Database backup fingerprint mismatch')
        for n in self.changed:
            if n in self.base and _stable_digest(self.backup,'files/'+n)!=self.base[n]:raise RuntimeError('Source backup fingerprint mismatch')

    def commit(self,health_check):
        self.quiescent();state=self.load()
        if state['phase']!='prepared':raise RuntimeError('Not prepared')
        self.verify_backups(state);self.verify_target(self.base);verify_exact(self.package,self.candidate);self.db_check()
        if self.db_hash()!=state['original']:raise RuntimeError('Database changed since backup')
        for n in self.changed:
            if n not in self.base and safe_path(self.target,n).exists():raise RuntimeError('Addition collision')
        state['phase']='applying';self.save(state)
        try:
            for i,n in enumerate(self.changed,1):
                self.progress('applying',i,len(self.changed))
                self.quiescent()
                source=safe_path(self.package,n); target=safe_path(self.target,n)
                if sha(source)!=self.candidate[n]:raise RuntimeError('Candidate drift during application')
                if n in self.base:
                    if not target.is_file() or sha(target)!=self.base[n]:raise RuntimeError('Target drift during application')
                elif target.exists():raise RuntimeError('Addition collision during application')
                atomic_copy(source,target)
            self.quiescent();self.db_check()
            if self.db_hash()!=state['original']:raise RuntimeError('Unexpected database write')
            self.db_replace(safe_path(self.backup,'migrated.sqlite3'),state['original'])
            self.verify_target(self.candidate);self.db_check()
            if self.db_hash()!=state['migrated'] or health_check() is not True:raise RuntimeError('Post-install health check failed')
            self.quiescent();self.db_check();self.verify_target(self.candidate)
            if self.db_hash()!=state['migrated']:raise RuntimeError('Health check modified database')
            state['phase']='committed';self.save(state)
        except BaseException as original:
            print('Campus Walk application failed; original traceback:',file=sys.stderr,flush=True)
            traceback.print_exception(type(original),original,original.__traceback__,file=sys.stderr)
            try:
                self.rollback()
            except BaseException as rollback_error:
                print('Campus Walk rollback could not complete; retain guard and evidence:',file=sys.stderr,flush=True)
                traceback.print_exception(type(rollback_error),rollback_error,rollback_error.__traceback__,file=sys.stderr)
                raise rollback_error from original
            raise

    def rollback(self):
        self.quiescent();state=self.load()
        if state['phase'] not in ('applying','rolling_back'):raise RuntimeError('Recovery is only allowed for interrupted application')
        self.verify_backups(state);self.db_check()
        # Never overwrite new writer data or unexpected external modifications.
        if self.db_hash() not in (state['original'],state['migrated']):raise RuntimeError('Database drift: retain guard and require manual recovery')
        if getattr(self.guard,'strict_inventory',False):
            from verify_target05612 import unexpected_inventory
            if unexpected_inventory(self.target,self.base|self.candidate,(self.db_relative,)):raise RuntimeError('Unexpected installed inventory: retain guard')
        # Check untouched source before performing any rollback writes.
        for n in set(self.base)-set(self.changed):
            if sha(safe_path(self.target,n))!=self.base[n]:raise RuntimeError('Untouched source drift: retain guard')
        for n in self.changed:
            p=safe_path(self.target,n)
            if p.exists() and sha(p) not in (self.base.get(n),self.candidate[n]):raise RuntimeError('Source drift: retain guard')
            if not p.exists() and n in self.base:raise RuntimeError('Missing original path: retain guard')
        state['phase']='rolling_back';self.save(state)
        for i,n in enumerate(self.changed,1):
            self.progress('rolling back',i,len(self.changed))
            self.quiescent();p=safe_path(self.target,n)
            # Recheck each target and backup immediately before the write, not
            # just at the beginning of a potentially long rollback.
            if p.exists() and sha(p) not in (self.base.get(n),self.candidate[n]):raise RuntimeError('Source drift during rollback: retain guard')
            if n in self.base:
                if not p.exists():raise RuntimeError('Missing original path: retain guard')
                source=safe_path(self.backup,'files/'+n)
                if _stable_digest(self.backup,'files/'+n)!=self.base[n]:raise RuntimeError('Source backup fingerprint mismatch')
                atomic_copy(source,p)
            elif p.exists():p.unlink()
        self.quiescent();self.db_check();current=self.db_hash()
        if current not in (state['original'],state['migrated']):raise RuntimeError('Database drift during rollback: retain guard')
        if _stable_digest(self.backup,'original.sqlite3')!=state['original']:raise RuntimeError('Database backup fingerprint mismatch')
        self.db_replace(safe_path(self.backup,'original.sqlite3'),current)
        self.verify_target(self.base);self.db_check()
        if self.db_hash()!=state['original']:raise RuntimeError('Rollback database verification failed')
        if any(safe_path(self.target,n).exists() for n in self.changed if n not in self.base):raise RuntimeError('Rollback addition removal failed')
        state['phase']='rolled_back';self.save(state)
