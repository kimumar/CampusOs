"""Pure scheduling and receipt rules shared by runtime and portable tests."""
from collections import Counter
from datetime import timedelta


def task_identity(row):
    return {'handler':row.task,'lease':row.lease_id,'fencing_token':row.lease_fencing_token,
            'host_id':row.lease_host,'host_fencing_token':row.lease_host_fencing_token}


def ordered_tasks(configured, due, now, priority):
    # Preserve critical priority classes; oldest due task first within class.
    return sorted(configured.items(),key=lambda entry:(priority(entry[0]),due.get(entry[0],now),entry[0]))


def cycle_outcome(results, error=''):
    if error:
        return ('interrupted' if error in ('WorkerStop','TaskStop','KeyboardInterrupt','SystemExit') else 'failed'),{}
    if not isinstance(results,dict):raise ValueError('Cycle result must be a mapping')
    allowed={'ok','failed','stale_claim','interrupted','paused','deferred_low_disk','skipped_existing_worker','partial','idle','deferred','review_required'}
    counts=Counter(value if isinstance(value,str) and value in allowed else 'unknown' for value in results.values())
    if any(counts.get(key) for key in ('failed','stale_claim','interrupted','unknown','skipped_existing_worker','partial','deferred','review_required')):state='partial'
    elif counts.get('deferred_low_disk'):state='partial'
    elif counts.get('ok'):state='success'
    else:state='idle'
    return state,dict(counts)


def loop_retry_seconds(failures):
    if type(failures) is not int or failures<1:raise ValueError('Invalid retry count')
    return min(300, 5*2**min(failures-1,6))


def claim_time(requested, actual):
    # A historical cycle timestamp cannot authorize a fresh, already-expired
    # claim. A future timestamp must not bring a not-due task forward.
    if requested>actual+timedelta(seconds=5):raise ValueError('Future worker claim time')
    return actual


def handler_outcome(summary):
    """Only classify explicit known outcome signals, not arbitrary numeric metrics."""
    if isinstance(summary,dict):
        if summary.get('deferred_budget') is True or summary.get('deferred') is True:return 'deferred'
        if summary.get('enabled') is False or summary.get('configured') is False:return 'idle'
        if summary.get('status') in ('partial','failed','error','interrupted'):return 'partial'
        for key in ('failed','failures','failed_sources','source_errors','errors','invalid'):
            value=summary.get(key)
            if (type(value) is int and value>0) or value is True or (isinstance(value,(list,dict)) and bool(value)):return 'partial'
        if summary.get('status') in ('idle','paused','skipped'):return 'idle'
        if summary.get('status') in ('success','ok') or summary.get('success') is True:return 'success'
        for key in ('attempted','processed','checked','events','sent','done'):
            if type(summary.get(key)) is int and summary[key]>0:return 'success'
        if any(key in summary for key in ('attempted','processed','checked','events','sent','done')):return 'idle'
    # Unknown/opaque outcomes cannot certify completion. Handler-specific
    # adapters may add an explicit outcome after reviewing their contract.
    return 'partial'


def receipt_summary(summary):
    """Compact evidence: no addresses, provider response bodies or arbitrary strings."""
    import hashlib,json
    keys=('attempted','processed','checked','events','sent','failed','failures','failed_sources','source_errors','invalid','coalesced','observations','cursor','passes_r80','reviewed','sources','matched','recognized','captured','staged','reminders')
    safe={'recovered_summary':True}
    if isinstance(summary,dict):
        for key in keys:
            value=summary.get(key)
            if type(value) is int and 0<=value<=2**63-1:safe[key]=value
        for key in ('enabled','configured','deferred_budget','deferred'):
            if type(summary.get(key)) is bool:safe[key]=summary[key]
    try: digest=hashlib.sha256(json.dumps(summary,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()
    except (TypeError,ValueError,OverflowError):digest=None
    return safe,digest


def classify_receipt(summary, handler=None):
    compact,digest=receipt_summary(summary)
    if not digest:return compact,digest,'partial'
    if handler is not None:
        from .worker_outcomes_r115 import named_outcome
        status=named_outcome(handler,summary)
        return compact,digest,status
    return compact,digest,handler_outcome(summary)
