"""Durable host deployment journal. Does not grant production approval.
Only pre-switch recovery may restore original workers; after switch intent
never automatically roll back a database or previous application image.
"""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import tempfile

ROOT = Path('/var/lib/campuswalk/release-transactions')
PHASES = {'prepared': {'workers_stop_intent', 'switch_intent', 'pre_switch_restored'},
          'workers_stop_intent': {'switch_intent', 'pre_switch_restored'},
          'switch_intent': {'web_healthy'}, 'web_healthy': {'completed'},
          'completed': set(), 'pre_switch_restored': set(), 'bootstrap_aborted_preserved': set()}
TERMINAL = {'completed', 'pre_switch_restored', 'bootstrap_aborted_preserved'}
SHA = re.compile(r'[0-9a-f]{40}\Z')
ID = re.compile(r'[0-9a-f]{12,64}\Z')
SERVICES = {'worker', 'autopilot', 'supervisor'}


def validate(row):
    common = {'schema','commit','mode','phase','old_web','workers','image'}
    if not isinstance(row, dict) or row.get('schema') not in (1,2) or set(row) != (common if row['schema']==1 else common|{'database','configuration_sha256'}):
        raise ValueError('Invalid deployment journal schema')
    if row['schema']==2 and (not re.fullmatch(r'[a-f0-9]{64}',row['database']) or not re.fullmatch(r'[a-f0-9]{64}',row['configuration_sha256'])):
        raise ValueError('Missing bound database or configuration identity')
    if not SHA.fullmatch(row['commit']) or row['mode'] not in {'deploy', 'bootstrap'} or row['phase'] not in PHASES:
        raise ValueError('Invalid deployment identity or phase')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}',row['image']):
        raise ValueError('Immutable candidate image ID required')
    if not isinstance(row['old_web'], str) or (row['old_web'] and not ID.fullmatch(row['old_web'])):
        raise ValueError('Invalid previous web identity')
    if (row['mode'] == 'deploy') != bool(row['old_web']):
        raise ValueError('Unexpected prior web for deployment mode')
    workers = row['workers']
    if not isinstance(workers, dict) or not set(workers) <= SERVICES or any(not ID.fullmatch(v) for v in workers.values()) or len(set(workers.values())) != len(workers):
        raise ValueError('Invalid worker identities')
    if row['mode'] == 'bootstrap' and workers:
        raise ValueError('Bootstrap cannot adopt previous workers')
    return row


def windows_replace(source, destination):
    import ctypes
    from ctypes import wintypes
    move = ctypes.WinDLL('kernel32', use_last_error=True).MoveFileExW
    move.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
    move.restype = wintypes.BOOL
    # Same-volume rename only; no COPY_ALLOWED. REPLACE_EXISTING | WRITE_THROUGH.
    if not move(str(source), str(destination), 0x1 | 0x8):
        raise ctypes.WinError(ctypes.get_last_error())


def durable_replace(source, destination, *, platform=None):
    if (platform or os.name) == 'nt':
        windows_replace(source, destination)
        return
    os.replace(source, destination)
    directory = os.open(Path(destination).parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


class Journal:
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / 'current.json'

    def read(self):
        if self.path.is_symlink():
            raise ValueError('Linked deployment journal')
        try:
            return validate(json.loads(self.path.read_text()))
        except FileNotFoundError:
            return None

    def write(self, row):
        validate(row)
        fd, name = tempfile.mkstemp(prefix='.journal-', dir=self.root)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                json.dump(row, out, sort_keys=True)
                out.write('\n'); out.flush(); os.fsync(out.fileno())
            durable_replace(name, self.path)
        finally:
            if os.path.exists(name): os.unlink(name)
        return row

    def begin(self, commit, mode, old_web, workers, image):
        old = self.read()
        if old and old['phase'] not in TERMINAL:
            raise ValueError('Unfinished deployment: recovery required before new deployment')
        if old:
            # Archive the terminal transaction before replacement, without overwriting history.
            fd, name = tempfile.mkstemp(prefix=old['commit']+'-', suffix='.json', dir=self.root)
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                json.dump(old, out, sort_keys=True); out.flush(); os.fsync(out.fileno())
        return self.write({'schema':1, 'commit':commit, 'mode':mode, 'phase':'prepared', 'old_web':old_web, 'workers':workers, 'image':image})

    def bind_runtime(self, commit, database, configuration_sha256):
        row=self.read()
        if not row or row['commit']!=commit or row['phase'] not in {'prepared','workers_stop_intent'}:
            raise ValueError('Runtime binding requires known pre-switch transaction')
        updated=dict(row,schema=2,database=database,configuration_sha256=configuration_sha256)
        if row['schema']==2 and updated!=row:
            raise ValueError('Runtime binding cannot change')
        return self.write(updated)

    def forward_runtime(self, commit, database, configuration_sha256):
        row=self.read()
        if not row or row['schema']!=2 or row['commit']!=commit or row['phase'] not in {'switch_intent','web_healthy'} or row['database']!=database or row['configuration_sha256']!=configuration_sha256:
            raise ValueError('Exact bound forward recovery runtime required')
        return row['image']

    def abort_bootstrap(self,commit,*,no_service_containers):
        row=self.read()
        if not row or row['commit']!=commit or row['mode']!='bootstrap' or row['phase']!='prepared' or no_service_containers is not True:
            raise ValueError('Only unexposed bootstrap may be aborted; preserve all volumes')
        row['phase']='bootstrap_aborted_preserved'
        return self.write(row)

    def advance(self, commit, phase):
        row = self.read()
        if row is None or row['commit'] != commit:
            raise ValueError('Deployment journal commit mismatch')
        if phase == row['phase']:
            return row
        if phase not in PHASES[row['phase']]:
            raise ValueError('Unsafe deployment phase transition')
        row['phase'] = phase
        return self.write(row)


def trusted_root():
    # Production host must provision this directory independently. Never follow links.
    if os.name != 'posix' or os.geteuid() != 0:
        raise ValueError('Root-controlled Linux deployment state required')
    for path in (ROOT, *ROOT.parents):
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('Unsafe deployment state directory')
    if ROOT.stat().st_mode & 0o077:
        raise ValueError('Deployment journal directory must be private (0700)')
    return ROOT


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['begin','advance','status','assert-clear','recovery-values','forward-image','bind-runtime','forward-runtime','abort-bootstrap'])
    p.add_argument('commit', nargs='?'); p.add_argument('value', nargs='?'); p.add_argument('old_web', nargs='?'); p.add_argument('workers', nargs='*'); p.add_argument('--image')
    a=p.parse_args(); j=Journal(trusted_root())
    if a.action=='begin':
        workers={}
        for item in a.workers:
            service, sep, ident=item.partition(':')
            if not sep or service in workers: raise ValueError('Duplicate or invalid worker')
            workers[service]=ident
        row=j.begin(a.commit,a.value,a.old_web or '',workers,a.image)
    elif a.action=='advance': row=j.advance(a.commit,a.value)
    elif a.action=='abort-bootstrap':
        # The root-owned wrapper independently enumerates the exact Compose project.
        if a.value!='no-service-containers':raise ValueError('Verified absence of exposure required')
        row=j.abort_bootstrap(a.commit,no_service_containers=True)
    elif a.action=='bind-runtime': row=j.bind_runtime(a.commit,a.value,a.old_web)
    elif a.action=='forward-runtime':
        print(j.forward_runtime(a.commit,a.value,a.old_web)); return
    else:
        row=j.read()
        if a.action=='assert-clear' and row and row['phase'] not in TERMINAL: raise ValueError('Unfinished deployment journal')
        if a.action=='forward-image':
            if not row or row['commit']!=a.commit or row['phase'] not in {'switch_intent','web_healthy','completed'}: raise ValueError('Known forward phase required')
            print(row['image']); return
        if a.action=='recovery-values':
            if not row or row['commit']!=a.commit or row['phase'] not in {'prepared','workers_stop_intent'} or row['mode']!='deploy': raise ValueError('Only known pre-switch deployment recovery supported')
            print(row['old_web']); print('\n'.join(k+':'+v for k,v in sorted(row['workers'].items())))
            return
    print(json.dumps(row,sort_keys=True))

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,TypeError,KeyError):
        raise SystemExit('Deployment journal check refused; inspect private recovery evidence.')
