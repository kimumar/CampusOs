"""Cooperative, run-specific cancellation. No schedule mutation or process killing."""
from contextlib import contextmanager
import os, subprocess, time
from pathlib import Path
from django.conf import settings
from contextvars import ContextVar
from django.utils import timezone
from campus_gigs.models import MaintenanceRun

WORKERS={'daily':'CampusWalk-CampusGigs-Daily','weekly':'CampusWalk-CampusGigs-Weekly','autopilot':'CampusWalk-CWIC-Autopilot'}
ACTIVE=ContextVar('cw_worker_run056y',default=None)
LAST_CHECKPOINT=ContextVar('cw_worker_checkpoint_m07',default=0.0)
class WorkerStop(RuntimeError):pass

def run_task(kind):
    if kind not in WORKERS:raise ValueError('Unknown worker')
    return 'cw056y_run_'+kind

def current(kind):
    return MaintenanceRun.objects.filter(task=run_task(kind)).order_by('-pk').first()

def stop_pending(run):
    return bool(run and MaintenanceRun.objects.filter(task='cw056y_stop',details__run_id=run.pk).exists())

def maintenance_lock_path():
    """Resolve the real Windows maintenance lock; no environment bypass flag."""
    if os.name != 'nt':
        return None
    return Path(os.environ.get('LOCALAPPDATA', '')) / 'CampusWalk-LiveRuntime' / 'maintenance.lock'


def checkpoint():
    run=ACTIVE.get()
    lock=maintenance_lock_path()
    if lock is not None and lock.is_file():
        raise WorkerStop('Campus Walk installation maintenance window')
    if stop_pending(run):raise WorkerStop('Owner requested cooperative stop')
    from cwic.worker_lock_m07 import check_cycle_lock
    check_cycle_lock()
    from campus_gigs.legacy_fence_r98 import check_worker_guard
    check_worker_guard()
    from cwic.task_control_m07 import checkpoint_task
    checkpoint_task()
    if run is not None and time.monotonic()-LAST_CHECKPOINT.get()>=30:
        # Checkpoint evidence measures progress, not independent process liveness.
        details={**run.details,'checkpoint_at':timezone.now().isoformat()}
        if MaintenanceRun.objects.filter(pk=run.pk,status='running',finished_at__isnull=True).update(details=details):
            run.details=details
            LAST_CHECKPOINT.set(time.monotonic())

def abandon_scheduled_family(kind):
    # Caller must hold the corresponding exclusive generation lock.
    kinds=('daily','weekly') if kind in ('daily','weekly') else ('autopilot',)
    return MaintenanceRun.objects.filter(task__in=[run_task(x) for x in kinds],status='running',finished_at__isnull=True).update(status='abandoned',finished_at=timezone.now())


def report_outcome(status):
    if status not in ('success','partial','idle','paused','skipped','failed','interrupted'):raise ValueError('Unknown worker result')
    run=ACTIVE.get()
    if run is not None:
        run.details={**run.details,'reported_outcome':status}


@contextmanager
def tracked(kind):
    if ACTIVE.get() is not None or kind not in WORKERS or scheduled_kind()!=kind:
        yield;return
    # Entry is inside the corresponding exclusive family lock. A prior open
    # record is superseded, not proof that its process died.
    from django.db import transaction
    with transaction.atomic():
        at=timezone.now()
        run=MaintenanceRun.objects.create(task=run_task(kind),details={'kind':kind,'checkpoint_at':at.isoformat(),'receipt_version':1})
    token=ACTIVE.set(run)
    checkpoint_token=LAST_CHECKPOINT.set(time.monotonic())
    try:
        checkpoint();yield
        # The primary receipt is already committed when an outcome is reported.
        if 'reported_outcome' not in run.details:checkpoint()
        run.status=run.details.get('reported_outcome','partial')
    except WorkerStop as exc:
        run.status='interrupted';run.details={**run.details,'reason':'maintenance' if 'maintenance window' in str(exc) else 'owner_stop'};raise
    except BaseException as exc:
        run.status='failed';run.details={**run.details,'error':type(exc).__name__};raise
    finally:
        LAST_CHECKPOINT.reset(checkpoint_token);ACTIVE.reset(token);run.finished_at=timezone.now()
        MaintenanceRun.objects.filter(pk=run.pk,status='running',finished_at__isnull=True).update(status=run.status,details=run.details,finished_at=run.finished_at)


def scheduled_kind():
    """Identify the actual scheduled PowerShell ancestor; no process termination."""
    if os.name!='nt':return None
    root=Path(settings.BASE_DIR).parent
    exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
    code=r"""
    $id=[int]$env:CW056Y_PID;$map=@{daily='Run-CampusGigs-Daily.ps1';weekly='Run-CampusGigs-Weekly.ps1';autopilot='Run-CampusWalk-Autopilot.ps1'}
    for($n=0;$n -lt 8 -and $id -gt 0;$n++){
     $p=Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction Stop;if(!$p){break}
     foreach($k in $map.Keys){$file=Join-Path $env:CW056Y_ROOT ('scripts\'+$map[$k]);$pattern='(?i)(?:^|\s)-File\s+(?:"'+[regex]::Escape($file)+'"|'+[regex]::Escape($file)+')(?=\s|$)';if([IO.Path]::GetFileName([string]$p.ExecutablePath) -ieq 'powershell.exe' -and [string]$p.CommandLine -match $pattern){Write-Output $k;exit 0}}
     $id=$p.ParentProcessId
    }
    """
    try:
        env={k:v for k,v in os.environ.items() if k.upper() in {'SYSTEMROOT','WINDIR','PATH','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA','PSMODULEPATH','SYSTEMDRIVE','COMPUTERNAME','USERNAME','USERDOMAIN','PROGRAMFILES','PROGRAMDATA'}}
        env.update(CW056Y_ROOT=str(root),CW056Y_PID=str(os.getpid()))
        result=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',code],env=env,capture_output=True,text=True,timeout=12,check=True).stdout.strip()
        return result if result in WORKERS else None
    except (OSError,subprocess.SubprocessError,UnicodeError):return None
