"""Durable scheduler receipts in existing MaintenanceRun storage.
Callers hold the OperationRun row lock and enclosing transaction. A receipt
never claims process death or rolls back previously committed handler effects.
"""
from .worker_recovery_rules_r111 import task_identity, cycle_outcome

HISTORY = 'cw_m07_handler_run'
CYCLE_HISTORY = 'cw_r111_autopilot_cycle'


def receipt_query(row):
    from campus_gigs.models import MaintenanceRun
    identity = task_identity(row)
    return MaintenanceRun.objects.filter(task=HISTORY, **{'details__'+key: value for key,value in identity.items()})


def start_receipt(row, at):
    from campus_gigs.models import MaintenanceRun
    return MaintenanceRun.objects.create(task=HISTORY, started_at=at, details={
        **task_identity(row), 'checkpoint_at':at.isoformat(), 'receipt_version':1,
        'handler_returned':False,'handler_started':False})


def active_receipt(row):
    rows = list(receipt_query(row).select_for_update().filter(status='running',finished_at__isnull=True)[:2])
    if len(rows)!=1:
        raise RuntimeError('Missing or duplicate active task receipt')
    return rows[0]


def abandon_receipt(row, at):
    if not row.lease_id:
        return 0
    # The caller owns the current locked OperationRun and has proved expiry.
    return receipt_query(row).filter(status='running',finished_at__isnull=True).update(status='abandoned',finished_at=at)


def finish_receipt(row, at, status, error='', *, next_due):
    receipt = active_receipt(row)
    if status in ('success','partial','deferred','idle') and receipt.details.get('handler_returned') is not True:
        raise RuntimeError('Cannot certify success before handler returned')
    details = {**receipt.details,'completion':status,'error_class':error[:100], 'next_due':next_due.isoformat()}
    receipt.status=status;receipt.finished_at=at;receipt.details=details
    receipt.save(update_fields=['status','finished_at','details'])


def mark_started(pk):
    from campus_gigs.models import MaintenanceRun
    row=MaintenanceRun.objects.get(pk=pk,status='running',finished_at__isnull=True)
    if row.details.get('handler_started') is not False:raise RuntimeError('Task already started')
    if MaintenanceRun.objects.filter(pk=pk,status='running',finished_at__isnull=True).update(details={**row.details,'handler_started':True})!=1:
        raise RuntimeError('Task receipt no longer active')


def mark_returned(pk, outcome=None):
    from campus_gigs.models import MaintenanceRun
    row=MaintenanceRun.objects.get(pk=pk,status='running',finished_at__isnull=True)
    if row.details.get('handler_started') is not True or row.details.get('handler_returned') is True:
        raise RuntimeError('Handler return requires a single started execution')
    details={**row.details,'handler_returned':True}
    if outcome is not None:
        from .worker_recovery_rules_r111 import classify_receipt
        interval=outcome.get('interval');summary=outcome.get('summary')
        if type(interval) is not int or interval<1:raise ValueError('Missing handler interval')
        compact,digest,status=classify_receipt(summary,row.details.get('handler'))
        details.update(result_summary=compact,result_digest=digest,result_interval=interval,result_outcome=status)
    if MaintenanceRun.objects.filter(pk=pk,status='running',finished_at__isnull=True).update(details=details)!=1:
        raise RuntimeError('Task receipt no longer active')


def begin_cycle_receipt(token, at):
    from campus_gigs.models import MaintenanceRun
    # A new outer cycle holds the exclusive cycle lock, hence an unfinished
    # prior receipt is superseded; this is not evidence of process death.
    MaintenanceRun.objects.filter(task=CYCLE_HISTORY,status='running',finished_at__isnull=True).update(status='abandoned',finished_at=at)
    return MaintenanceRun.objects.create(task=CYCLE_HISTORY,started_at=at,details={'token':token,'receipt_version':1})


def end_cycle_receipt(token, at, results=None, error=''):
    from campus_gigs.models import MaintenanceRun
    state,counts=cycle_outcome(results,error)
    row=MaintenanceRun.objects.select_for_update().filter(task=CYCLE_HISTORY,details__token=token,status='running',finished_at__isnull=True).first()
    if row is None:return False
    row.status=state;row.finished_at=at;row.details={**row.details,'counts':counts,'error_class':error[:100]}
    row.save(update_fields=['status','finished_at','details'])
    return True


def recovery_disposition(details):
    if details.get('handler_returned') is True:
        if type(details.get('result_interval')) is int and details['result_interval']>0 and 'result_summary' in details and details.get('result_outcome') in ('success','partial','deferred','idle'):
            return 'finalize'
        return 'review'
    return 'retry' if details.get('handler_started') is False else 'review'
