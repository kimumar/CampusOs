"""Managed Windows private daemon lifecycle. No arbitrary executable or remote host.
Only starts a verified hash-pinned runtime, including managed acquisition.
Never terminates existing services. Owner-reviewed OS isolation is required.
"""
import json
import os
from pathlib import Path
import subprocess
import time
from cwic.local_model_identity_r127 import file_digest


def validate_listeners(rows, executable, expected_sha):
    if not isinstance(rows,list) or len(rows)>8:raise ValueError('Invalid private daemon listener inventory')
    if not rows:return None
    ids=set()
    for row in rows:
        if not isinstance(row,dict) or row.get('address') not in ('127.0.0.1','::1') or type(row.get('pid')) is not int or row['pid']<=0 or not isinstance(row.get('executable'),str):raise ValueError('Private AI listener is not loopback-only')
        p=Path(row['executable'])
        if not p.is_absolute() or not p.is_file() or not os.path.samefile(p,executable) or file_digest(p)!=expected_sha:raise ValueError('Unexpected Ollama listener executable')
        ids.add(row['pid'])
    if len(ids)!=1 or not any(r['address']=='127.0.0.1' for r in rows):raise ValueError('One IPv4 loopback daemon required')
    return ids.pop()


def windows_listeners():
    system=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    if not system.is_absolute() or not system.is_file():raise ValueError('Windows system PowerShell required')
    command=r"""$ErrorActionPreference='Stop'; $rows=@(Get-NetTCPConnection -State Listen | Where-Object {$_.LocalPort -eq 11434} | ForEach-Object {$p=Get-CimInstance Win32_Process -Filter ('ProcessId='+$_.OwningProcess); if(!$p -or !$p.ExecutablePath){throw 'Unverified process'}; [pscustomobject]@{address=$_.LocalAddress;pid=[int]$_.OwningProcess;executable=$p.ExecutablePath}}); ConvertTo-Json -InputObject $rows -Compress"""
    raw=subprocess.run([str(system),'-NoProfile','-NonInteractive','-Command',command],check=True,timeout=20,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL).stdout
    if len(raw)>16384:raise ValueError('Oversized listener inventory')
    return json.loads(raw)


def ensure_windows_daemon(data):
    if os.name!='nt':raise ValueError('Managed Windows daemon is Windows-only')
    exe=data['ollama_executable'];pin=data['runtime_sha256']
    if file_digest(exe)!=pin:raise ValueError('Runtime executable changed')
    existing=validate_listeners(windows_listeners(),exe,pin)
    if existing is not None:return existing
    if data.get('isolation_reviewed') is not True or data.get('owner_authorized') is not True:raise ValueError('Owner-approved isolated runtime required')
    # Do not pass application/DB credentials or unrelated API secrets to Ollama.
    keep={'systemroot','windir','path','pathext','systemdrive','temp','tmp','userprofile','localappdata','appdata','programdata','comspec','processor_architecture','number_of_processors','programfiles','programfiles(x86)'}
    env={**{k:v for k,v in os.environ.items() if k.lower() in keep},'OLLAMA_HOST':'127.0.0.1:11434','OLLAMA_MODELS':str(data['models_dir']),'OLLAMA_NO_CLOUD':'1','OLLAMA_NUM_PARALLEL':'1','OLLAMA_MAX_LOADED_MODELS':'1','OLLAMA_MAX_QUEUE':'1','OLLAMA_CONTEXT_LENGTH':'4096','OLLAMA_KEEP_ALIVE':'1m'}
    for key in list(env):
        if key.lower() in ('http_proxy','https_proxy','all_proxy'):env.pop(key)
    proc=subprocess.Popen([str(exe),'serve'],cwd=exe.parent,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        end=time.monotonic()+60
        while time.monotonic()<end:
            if proc.poll() is not None:raise ValueError('Managed private daemon exited')
            pid=validate_listeners(windows_listeners(),exe,pin)
            if pid is not None:
                if pid!=proc.pid:raise ValueError('Unexpected listener appeared during startup')
                return pid
            time.sleep(1)
        raise TimeoutError('Private daemon startup deadline exceeded')
    except BaseException:
        # Only the Popen handle created here may be stopped. Never kill a
        # pre-existing daemon or a different PID that won a listener race.
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
        raise
