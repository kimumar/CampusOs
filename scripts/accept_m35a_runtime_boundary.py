"""Opt-in kernel acceptance, isolated Linux cgroup v2 only. No Ollama or live data.
Run as administrator on a disposable host, never against an existing group.
"""
import argparse
import os
from pathlib import Path
import secrets
import select
import subprocess
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from cwic.runtime_boundary_m35a import RuntimeBoundary,populated


def run(case):
    root=Path('/sys/fs/cgroup')
    if sys.platform!='linux' or not (root/'cgroup.controllers').is_file():
        raise RuntimeError('Linux cgroup v2 required')
    group=root/('campuswalk-m35a-test-'+secrets.token_hex(12))
    group.mkdir();runtime=child=guard=None
    try:
        # Only our fresh test process joins the unique test group, before spawning.
        code="import os,sys,subprocess,time; open(sys.argv[1]+'/cgroup.procs','w').write(str(os.getpid())); p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(90)']); print(p.pid,flush=True); time.sleep(90)"
        child=subprocess.Popen([sys.executable,'-c',code,str(group)],stdout=subprocess.PIPE,text=True)
        if not select.select([child.stdout],[],[],10)[0]:raise RuntimeError('Test tree did not start')
        descendant=int(child.stdout.readline());
        if descendant<=1 or descendant==child.pid:raise RuntimeError('Invalid descendant')
        assert set((group/'cgroup.procs').read_text().split())=={str(child.pid),str(descendant)}
        runtime=RuntimeBoundary({'stop_margin_seconds':2},'disposable',os.open(group/'cgroup.kill',os.O_WRONLY),os.open(group/'cgroup.events',os.O_RDONLY))
        assert populated(runtime.events)
        guard=runtime.arm(time.monotonic(),10)
        if case=='clean':
            assert guard.finish(True)=='finished' and populated(runtime.events) and child.poll() is None
        elif case=='extension':
            guard.extend(16);time.sleep(max(0,guard.started+8.2-time.monotonic()));guard.check()
            assert guard.finish(True)=='finished' and populated(runtime.events)
        elif case=='parent_eof':
            guard.sock.close();assert guard.child.wait(timeout=12)==0;guard.result='stopped'
            assert not populated(runtime.events);child.wait(timeout=5)
        elif case=='deadline':
            guard.child.wait(timeout=13);assert guard.finish(True)=='stopped';assert not populated(runtime.events);child.wait(timeout=5)
        print(case+': PASS (disposable kernel tree only)')
    finally:
        if guard is not None and guard.result is None and not guard.sock._closed:guard.finish(False)
        if runtime is not None:runtime.close()
        # This unique group was created by this invocation, not user input.
        (group/'cgroup.kill').write_text('1')
        if child is not None:child.wait(timeout=10);child.stdout.close()
        until=time.monotonic()+5
        while 'populated 1' in (group/'cgroup.events').read_text() and time.monotonic()<until:time.sleep(.05)
        group.rmdir()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--confirm-disposable-cgroup',action='store_true');p.add_argument('--case',choices=['deadline','parent_eof','clean','extension'],required=True);args=p.parse_args()
    if not args.confirm_disposable_cgroup:p.error('Explicit disposable-host confirmation required')
    run(args.case)
