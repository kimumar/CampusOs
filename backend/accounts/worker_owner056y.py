"""Owner-only local Task Scheduler bridge. Never accepts executable/path from HTTP."""
import json, os, subprocess
from pathlib import Path
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponseForbidden, HttpResponseBadRequest
from django.db import transaction, OperationalError
from django.shortcuts import render, redirect
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from campus_gigs.models import MaintenanceRun
from .worker_run056y import WORKERS,current,stop_pending,run_task
from .worker_rules_m07 import allowed_action,checkpoint_health
from django.utils.dateparse import parse_datetime

# Fixed allowlist; validate exact task action and single-instance policy on every request.
SCRIPT=r'''
$ErrorActionPreference='Stop'
$map=@{daily=@('CampusWalk-CampusGigs-Daily','Run-CampusGigs-Daily.ps1');weekly=@('CampusWalk-CampusGigs-Weekly','Run-CampusGigs-Weekly.ps1');autopilot=@('CampusWalk-CWIC-Autopilot','Run-CampusWalk-Autopilot.ps1')}
$rows=@()
if($env:CW056Y_ACTION -ne 'status' -and (Test-Path -LiteralPath (Join-Path $env:LOCALAPPDATA 'CampusWalk-LiveRuntime\maintenance.lock'))){throw 'Installation maintenance active'}
foreach($k in @('daily','weekly','autopilot')){
 $name=$map[$k][0];$file=Join-Path $env:CW056Y_ROOT ('scripts\'+$map[$k][1]);$ts=@(Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)
 if($ts.Count -ne 1){$rows+=@{key=$k;name=$name;state='Missing or ambiguous';valid=$false};continue}
 $t=$ts[0];$actions=@($t.Actions);$valid=$false
 if($actions.Count -eq 1){$a=$actions[0];$pattern='(?i)^(?:\s*(?:-NoProfile|-NonInteractive|-NoLogo|-ExecutionPolicy\s+Bypass)\s+)*-File\s+(?:"'+[regex]::Escape($file)+'"|'+[regex]::Escape($file)+')\s*$';$valid=([IO.Path]::GetFileName([string]$a.Execute) -ieq 'powershell.exe') -and ([string]$a.Arguments -match $pattern) -and ($t.Settings.MultipleInstances -eq 'IgnoreNew') -and (Test-Path -LiteralPath $file -PathType Leaf)}
 $i=Get-ScheduledTaskInfo -TaskName $name -TaskPath $t.TaskPath
 if($env:CW056Y_ACTION -eq 'start' -and $env:CW056Y_KIND -eq $k){
  if(!$valid -or !$t.Settings.Enabled -or $t.State -ne 'Ready'){throw 'Task not available for manual start'}
  if($k -in @('daily','weekly')){ $other=if($k -eq 'daily'){$map.weekly[0]}else{$map.daily[0]};if(@(Get-ScheduledTask -TaskName $other -ErrorAction SilentlyContinue|Where-Object{$_.State -eq 'Running'}).Count){throw 'Other recruitment worker running'} }
  Start-ScheduledTask -TaskName $name -TaskPath $t.TaskPath
 }
 if($env:CW056Y_KIND -eq $k -and $env:CW056Y_ACTION -in @('pause','resume')){
  if(!$valid){throw 'Task identity not verified'}
  if($env:CW056Y_ACTION -eq 'pause'){
   if(!$t.Settings.Enabled -or $t.State -ne 'Ready'){throw 'Only idle enabled tasks can be paused'}
   Disable-ScheduledTask -TaskName $name -TaskPath $t.TaskPath | Out-Null
  }else{
   if($t.Settings.Enabled -or $t.State -ne 'Disabled'){throw 'Only disabled verified tasks can be resumed'}
   Enable-ScheduledTask -TaskName $name -TaskPath $t.TaskPath | Out-Null
  }
  $t=Get-ScheduledTask -TaskName $name -TaskPath $t.TaskPath
  $i=Get-ScheduledTaskInfo -TaskName $name -TaskPath $t.TaskPath
  if([bool]$t.Settings.Enabled -ne ($env:CW056Y_ACTION -eq 'resume')){throw 'Schedule change not confirmed'}
 }
 $rows+=@{key=$k;name=$name;state=[string]$t.State;valid=[bool]$valid;enabled=[bool]$t.Settings.Enabled;last=$i.LastRunTime.ToString('yyyy-MM-dd HH:mm:ss');next=$i.NextRunTime.ToString('yyyy-MM-dd HH:mm:ss');last_epoch=([DateTimeOffset]$i.LastRunTime).ToUnixTimeSeconds();result=$i.LastTaskResult}
}
ConvertTo-Json -InputObject @($rows) -Depth 4 -Compress
'''

def local_enabled():
    return os.name=='nt' and settings.DEBUG and os.environ.get('CW_LOCAL_EXPLICIT_HOSTS')=='1' and bool(os.environ.get('CW_LIVE_ACTIVATION_FILE')) and Path(os.environ['CW_LIVE_ACTIVATION_FILE']).is_file()

def scheduler(action='status',kind=''):
    if action not in ('status','start','pause','resume') or (action!='status' and kind not in WORKERS):raise ValueError('Unknown operation')
    if not local_enabled():return []
    if action!='status' and maintenance_active():raise ValueError('Installation maintenance active')
    exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
    env={k:v for k,v in os.environ.items() if k.upper() in {'SYSTEMROOT','WINDIR','PATH','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA','PSMODULEPATH','SYSTEMDRIVE','COMPUTERNAME','USERNAME','USERDOMAIN','PROGRAMFILES','PROGRAMDATA'}}
    env.update(CW056Y_ROOT=str(Path(settings.BASE_DIR).parent),CW056Y_ACTION=action,CW056Y_KIND=kind)
    cp=subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',SCRIPT],env=env,capture_output=True,timeout=25,check=True)
    rows=json.loads(cp.stdout.decode('utf-8-sig'))
    if not isinstance(rows,list) or any(not isinstance(r,dict) or r.get('key') not in WORKERS for r in rows):
        raise ValueError('Unverified scheduler response')
    if len({r['key'] for r in rows})!=len(rows):raise ValueError('Ambiguous scheduler response')
    if action!='status':
        row=next((r for r in rows if r['key']==kind),None)
        if not row or row.get('valid') is not True:raise ValueError('Target task not verified after dispatch')
        if action in ('pause','resume') and row.get('enabled') is not (action=='resume'):
            raise ValueError('Schedule state not confirmed')
    return rows

def maintenance_active():
    from accounts import worker_run056y
    path=worker_run056y.maintenance_lock_path()
    return bool(path and path.is_file())

def tracked_active(row,run):
    # A stale DB record from a previous schedule cannot stop a later execution.
    return bool(row and row.get('valid') and row.get('state')=='Running' and run and run.status=='running' and run.finished_at is None and run.started_at.timestamp() >= row.get('last_epoch',2**63)-5)

def audit(user,kind,action,status,run=None):
    return MaintenanceRun.objects.create(task='cw056y_stop' if action=='stop' and status=='requested' else 'cw056y_control',status=status,finished_at=None if status=='dispatching' else timezone.now(),details={'worker':kind,'action':action,'owner_id':str(user.pk),'run_id':run.pk if run else None})

@transaction.atomic
def request_stop(user,kind,run):
    if not run:raise ValueError('No verified cooperative run')
    # Force a write lock even on SQLite; do not issue duplicate stop intents.
    current_run=MaintenanceRun.objects.select_for_update().filter(pk=run.pk,task=run_task(kind),status='running',finished_at__isnull=True).first()
    if current_run is None:raise ValueError('Worker run ended')
    if MaintenanceRun.objects.filter(pk=run.pk,status='running',finished_at__isnull=True).update(status='running')!=1:raise ValueError('Worker run ended')
    if not stop_pending(current_run):audit(user,kind,'stop','requested',current_run)

@never_cache
@staff_member_required(login_url='/admin/login/')
@csrf_protect
@require_http_methods(['GET','POST'])
def dashboard(request):
    if not request.user.is_active or not request.user.is_superuser:return HttpResponseForbidden()
    local=local_enabled() and request.META.get('REMOTE_ADDR') in ('127.0.0.1','::1')
    if request.method=='POST':
        if not local:return HttpResponseForbidden('Worker actions require the active local owner console.')
        kind=request.POST.get('worker');action=request.POST.get('action')
        if kind not in WORKERS or action not in ('start','stop','pause','resume'):return HttpResponseBadRequest('Invalid worker action')
        if action in ('pause','resume') and request.POST.get('confirm')!='yes':return HttpResponseBadRequest('Confirm the schedule change.')
        attempt=None
        try:
            if maintenance_active():raise ValueError('Installation maintenance active')
            rows=scheduler();row=next((r for r in rows if r['key']==kind),None);run=current(kind)
            if not row or not row.get('valid'):raise ValueError('Unverified scheduled task')
            if action in ('start','pause','resume'):
                if not allowed_action(action,row):raise ValueError('Worker not ready')
                # Record intent before dispatch. A timeout may have applied the OS action.
                attempt=audit(request.user,kind,action,'dispatching')
                scheduler(action,kind)
                attempt.status='requested' if action=='start' else 'confirmed'
                attempt.finished_at=timezone.now()
                attempt.save(update_fields=['status','finished_at'])
            else:
                if not tracked_active(row,run):raise ValueError('No verified cooperative run')
                request_stop(request.user,kind,run)
            return redirect('cw_workers056y')
        except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError, OperationalError):
            if attempt is not None:
                attempt.status='outcome_unknown';attempt.finished_at=timezone.now();attempt.save(update_fields=['status','finished_at'])
            else:audit(request.user,kind,action,'rejected')
            return HttpResponseBadRequest('Worker action refused: task identity, state, permissions or runtime could not be verified. Refresh the observed scheduler state before retrying; no process was forcibly terminated.')
    error=''
    try: rows=scheduler() if local else []
    except (ValueError,OSError,subprocess.SubprocessError):rows=[];error='Task Scheduler could not be read. No actions available.'
    for kind,name in WORKERS.items():
        if not any(row['key']==kind for row in rows):rows.append({'key':kind,'name':name,'state':'Unavailable','valid':False})
    maintenance=maintenance_active()
    for row in rows:
        run=current(row['key']);row['run']=run
        for action in ('start','pause','resume'):
            row['can_'+action]=local and allowed_action(action,row,maintenance)
        row['can_stop']=local and not maintenance and tracked_active(row,run) and not stop_pending(run)
        row['stop_pending']=tracked_active(row,run) and stop_pending(run)
        row['last_success']=MaintenanceRun.objects.filter(task=run_task(row['key']),status='success',finished_at__isnull=False).order_by('-finished_at').first()
        try: point=parse_datetime((run.details or {}).get('checkpoint_at','')) if run else None
        except (ValueError,TypeError):point=None
        row['checkpoint_state'],row['checkpoint_age']=checkpoint_health(run.status if run else '',run.finished_at if run else None,point,timezone.now())
        row['recent_runs']=MaintenanceRun.objects.filter(task=run_task(row['key'])).order_by('-pk')[:5]
    return render(request,'accounts/workers056y.html',{'rows':rows,'local':local,'error':error,'maintenance':maintenance,'history':MaintenanceRun.objects.filter(task__in=['cw056y_stop','cw056y_control']).order_by('-pk')[:20]})
