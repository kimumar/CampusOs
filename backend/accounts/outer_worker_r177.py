"""Exact local scheduler bridge. Never executes supplied paths or commands.
The durable executive receipt commits before dispatch; uncertainty is never retried automatically.
"""
from django.utils import timezone
from .worker_owner056y import local_enabled,scheduler,maintenance_active,tracked_active,request_stop,audit
from .worker_run056y import current,stop_pending,WORKERS
from .worker_rules_m07 import allowed_action
from .executive_action_rules_r176 import digest

def snapshot(args):
    if not local_enabled():raise ValueError('Verified local owner console required')
    row=next((r for r in scheduler() if r['key']==args['worker']),None);run=current(args['worker'])
    if not row or not row['valid']:raise ValueError('Unverified scheduler identity')
    data={k:row.get(k) for k in ('key','name','state','valid','enabled','last_epoch','last','next','result')}
    data.update(run=run.pk if run else None,run_status=run.status if run else None,stop_pending=stop_pending(run),maintenance=maintenance_active())
    return digest(data),data

def dispatch(actor,args,before):
    from .business_m09 import owner
    owner(actor);name=args['worker'];operation=args['operation']
    _,state=snapshot(args)
    if state!=before or state['maintenance']:raise ValueError('Scheduler state changed; no dispatch')
    run=current(name)
    if operation=='stop':
        if not tracked_active(state,run) or stop_pending(run):raise ValueError('No verified cooperative run')
        request_stop(actor,name,run);return 'requested'
    if not allowed_action(operation,state):raise ValueError('Scheduler action unavailable')
    attempt=audit(actor,name,operation,'dispatching')
    try:scheduler(operation,name)
    except Exception:
        attempt.status='outcome_unknown';attempt.finished_at=timezone.now();attempt.save(update_fields=['status','finished_at']);raise
    attempt.status='requested' if operation=='start' else 'confirmed';attempt.finished_at=timezone.now();attempt.save(update_fields=['status','finished_at']);return attempt.status
