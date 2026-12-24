"""Autonomous source qualification and publication orchestration for Release 042.

No owner approval queue is used for routine source discovery. Only a small,
explicit allowlist of documented public job-board APIs is auto-enabled. Other
sources remain discovery-only and are never represented as permission-approved.
"""
from collections import Counter
from datetime import timedelta
from django.db import DatabaseError
from django.db.models import F
import time
from .qualification_db056z import write
from .qualification_rules056z import failure_count, failure_info
from cwic.source_fence056 import same_recruitment_probe
from django.utils import timezone

from .models import JobSource, SourceEvidence037, MaintenanceRun
from .automation035 import ADAPTERS
from .adapters036 import collect, hosts_for
from .engine036 import config, FEEDS
from .safety036 import Transport, checked, FetchError
from urllib.robotparser import RobotFileParser
from . import licensed040 as licensed
from . import aggregators043a as agg
from .autonomy_policy042 import (
    POLICY_VERSION, PUBLIC_API_POLICIES, policy_for, owner_disabled,
    source_due, retry_delay_hours, usable_response, valid_row_shape, approval_still_current, explicit_access_denial,
)

TASK = "gigs042_source_autonomy"
APPROVAL_DAYS = 7
DEFAULT_BATCH = 40


def _robots_allows(transport, host, url):
    parser = RobotFileParser()
    try:
        raw = transport.get("https://" + host + "/robots.txt", limit=200_000)
    except FetchError as exc:
        if str(exc) != "HTTP 404":
            raise
        raw = b""
    parser.parse(raw.decode("utf-8", "replace").splitlines() or ["User-agent: *", "Disallow:"])
    if not parser.can_fetch("CampusWalkJobDiscovery", url):
        raise ValueError("robots.txt prohibits this source")


def _candidate_links_are_direct(provider, candidates):
    """Reject any provider response that is not an individual HTTPS vacancy."""
    from .automation035 import HOSTS
    if provider in agg.PROVIDERS:return all(agg.valid_link(provider,row.get('application_url')) for row in candidates)
    if provider == "structured":
        from .structured035 import job_url
        from urllib.parse import urlsplit
        for row in candidates:
            if not isinstance(row, dict) or not job_url(row.get("application_url", ""), urlsplit(row.get("application_url", "")).hostname):
                return False
        return True
    if provider in ('personio', 'recruitee'):
        from urllib.parse import urlsplit
        from .feed_adapters035 import root_config
        import re
        for row in candidates:
            try:
                url = row['application_url']; parsed = urlsplit(url)
                host = root_config(provider, 'https://' + str(parsed.hostname))
                checked(url, {host})
                pattern = r'/job/\d+/?' if provider == 'personio' else r'/o/[A-Za-z0-9_-]+/?'
                if not re.fullmatch(pattern, parsed.path): return False
            except (ValueError, TypeError, KeyError): return False
        return True
    allowed = set(HOSTS.get(provider, ()))
    for row in candidates:
        if not isinstance(row, dict):
            return False
        url = row.get("application_url")
        if not isinstance(url, str) or not url:
            return False
        try:
            parsed = checked(url, allowed)
        except (ValueError, TypeError):
            return False
        if not parsed.path.strip("/"):
            return False
    return True


def _auto_approve_one(source, evidence, now):
    policy = policy_for(source.access_method)
    if not policy:
        return "not_eligible", 0, 0
    if owner_disabled(evidence):
        return "owner_disabled", 0, 0
    if not source_due(evidence, now):
        return "not_due", 0, 0

    cfg = config(source)
    # The provider adapter uses its documented public API host, fixed paths,
    # bounded response sizes, no redirects, and a small per-source request cap.
    transport = Transport(hosts_for(cfg), budget=8, timeout=10, delay=0.25, max_bytes=2_000_000)
    if source.access_method == "structured":
        # Public page discovery is allowed only when the host's robots policy
        # permits this crawler. The structured adapter repeats this check per URL.
        _robots_allows(transport, cfg["host"], source.base_url)
    result = agg.probe(cfg, transport) if source.access_method in agg.PROVIDERS else collect(cfg, transport)
    if not usable_response(result):
        raise ValueError("Provider returned no usable listing response")
    # The endpoint is the source-level test. Individual malformed or off-board
    # vacancy links are excluded in ingestion, not used to disable a whole board.
    candidates = result["candidates"]
    usable = [row for row in candidates if valid_row_shape(row) and
              _candidate_links_are_direct(source.access_method, [row])]

    def commit():
        locked = JobSource.objects.select_for_update().get(pk=source.pk)
        current = SourceEvidence037.objects.select_for_update().get(pk=evidence.pk)
        if owner_disabled(current):
            return "owner_disabled", 0, transport.requests
        if not same_recruitment_probe(source,evidence,locked,current):
            return "changed_during_probe", 0, transport.requests
        locked.enabled = True
        locked.distribution_permitted = True
        locked.terms_checked_at = now
        # Approval is not a successful vacancy ingestion. Do not advance its clock.
        locked.last_error = ""
        locked.save(update_fields=["enabled", "distribution_permitted", "terms_checked_at", "last_error"])
        current.status = "connected" if usable else "connected_empty"
        current.permission_url = ("https://" + cfg["host"] + "/robots.txt") if source.access_method == "structured" else policy["permission_url"]
        current.permission_note = (
            "Release 043a documented source policy. " + policy["basis"] +
            (" Factual fields and unchanged credited provider Apply URL are stored; " if source.access_method in agg.PROVIDERS else " Only factual fields and direct employer/ATS application URL are stored; ") +
            "full job descriptions are not republished. This is not a vendor endorsement. "
            "The source is re-probed every 7 days. Access restrictions stop publication; transient endpoint errors use backoff."
        )
        current.permission_expires = now + timedelta(days=APPROVAL_DAYS)
        current.last_probe = now
        current.last_error = ""
        current.raw_count = len(candidates)
        current.details = {
            **(current.details or {}),
            "approval_mode": "automatic_limited_public_api",
            "policy_version": POLICY_VERSION,
            "permission_basis": "documented_public_job_posting_api",
            "description_redistribution": False,
            "direct_application_links_only": source.access_method not in agg.PROVIDERS,
            "robots_checked": source.access_method in ("personio", "recruitee", "structured"),
            "api_host": policy["api_host"],
            "request_count": transport.requests,
            "raw_count": len(candidates),
            "probe_bad_rows": len(candidates) - len(usable),
            "probe_partial": bool(result.get("errors") or result.get("partial")),
            "auto_approval_failures": 0,
        }
        current.save()
        return "approved", len(candidates), transport.requests
    return write(commit)


def auto_approve_public_sources(batch=DEFAULT_BATCH, force=False, progress=None, seconds=120):
    """Bound qualification admission; close query cursors before network or writes.

    The soft time budget stops admission of new probes, not an in-flight request.
    Database/schema failures remain fatal; ordinary provider errors are isolated.
    """
    from django.db.models import Q, Case, When, Value, IntegerField
    from accounts.worker_run056y import checkpoint, WorkerStop
    from .autonomous_feeds056 import qualify, MODE
    progress = progress or (lambda stage: None)
    now = timezone.now()
    deadline = time.monotonic() + max(1, min(300, int(seconds)))
    counts = Counter()
    errors = []
    def note(exc, source_id=None):
        if len(errors) < 20:
            errors.append({**failure_info(exc), 'source_id': source_id})
    progress('source_qualification_publishers')
    try:
        publisher_report = qualify(limit=5)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        publisher_report = {'approved':0,'configuration_error':True,'failed':1}
        note(exc)
    counts['approved'] += publisher_report['approved']
    counts['failed'] += publisher_report.get('failed',0)
    try:
        limit = max(1, min(100, int(batch)))
    except (TypeError, ValueError):
        limit = DEFAULT_BATCH
    progress('source_qualification_policy_cleanup')
    unsupported = SourceEvidence037.objects.filter(
        Q(source__terms_checked_at__isnull=True) | Q(source__distribution_permitted=False),
        status__in=['discovered','review_required','degraded'],
    ).exclude(details__approval_mode=MODE).exclude(source__access_method__in=list(PUBLIC_API_POLICIES)).exclude(
        source__access_method=licensed.PROVIDER).select_related('source')
    # Materialize IDs; do not mutate a live SQLite cursor's underlying table.
    cleanup_ids=list(unsupported.order_by('pk').values_list('pk',flat=True))
    cleanup_deadline=min(deadline,time.monotonic()+30)
    for index,pk in enumerate(cleanup_ids):
        checkpoint()
        if index>=250 or time.monotonic() >= cleanup_deadline:
            counts['cleanup_deferred'] += len(cleanup_ids)-index
            break
        def cleanup():
            ev = unsupported.filter(pk=pk).first()
            if not ev: return 'changed_during_probe'
            source = JobSource.objects.select_for_update().get(pk=ev.source_id)
            current = SourceEvidence037.objects.select_for_update().get(pk=pk)
            if not isinstance(current.details,dict):return 'invalid_metadata'
            if owner_disabled(current):return 'owner_disabled'
            if not same_recruitment_probe(ev.source,ev,source,current):return 'changed_during_probe'
            if source.enabled:JobSource.objects.filter(pk=source.pk).update(enabled=False)
            current.status='discovery_only';current.last_error='No automatic public-API publication policy; replaced by supported sources'
            current.details={**current.details,'approval_mode':'discovery_only','policy_version':POLICY_VERSION}
            current.save(update_fields=['status','last_error','details'])
            return 'discovery_only'
        outcome = write(cleanup)
        counts[outcome] += 1
        if outcome=='invalid_metadata':counts['failed']+=1
    progress('source_qualification_public_api')
    qs = JobSource.objects.filter(access_method__in=list(PUBLIC_API_POLICIES)).annotate(
        partner_priority=Case(When(access_method__in=list(agg.PROVIDERS),then=Value(0)),default=Value(1),output_field=IntegerField())
    ).order_by('partner_priority',F('evidence037__last_probe').asc(nulls_first=True),'pk')
    ids = list(qs.values_list('pk',flat=True))
    processed=0
    for index, pk in enumerate(ids):
        checkpoint()
        if processed >= limit or time.monotonic() >= deadline:
            counts['deferred_scan'] += len(ids)-index
            break
        source = JobSource.objects.filter(pk=pk).first()
        if source is None:continue
        evidence=SourceEvidence037.objects.filter(source=source).first()
        if evidence is None:
            evidence,_=write(lambda: SourceEvidence037.objects.get_or_create(source=source))
        if not isinstance(evidence.details,dict):
            # Unknown owner/evidence state is not safe to modify or auto-approve.
            counts['invalid_metadata']+=1;counts['failed']+=1
            note(ValueError('Invalid source metadata'),pk)
            continue
        if owner_disabled(evidence):counts['owner_disabled']+=1;continue
        if not force and not source_due(evidence,now):counts['not_due']+=1;continue
        processed+=1;counts['attempted']+=1
        if processed % 5 == 0:progress('source_qualification_public_api')
        try:
            status, raw, requests = _auto_approve_one(source,evidence,now)
            counts[status]+=1;counts['raw_candidates']+=raw;counts['requests']+=requests
        except (DatabaseError,WorkerStop) as exc:
            exc.qualification_source_id=pk
            # Never treat a failed DB write or owner stop as a failed publisher.
            raise
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError,OSError) as exc:
            note(exc,pk)
            def record_failure():
                locked=JobSource.objects.select_for_update().get(pk=source.pk)
                current=SourceEvidence037.objects.select_for_update().get(pk=evidence.pk)
                if owner_disabled(current) or not same_recruitment_probe(source,evidence,locked,current):return 'changed_during_probe'
                details=dict(current.details)
                failures=failure_count(details.get('auto_approval_failures'))+1
                current.status='degraded';current.last_probe=now;current.last_error=type(exc).__name__[:240]
                current.details={**details,'approval_mode':'automatic_limited_public_api','policy_version':POLICY_VERSION,
                                 'auto_approval_failures':failures,'retry_after_hours':retry_delay_hours(failures),'last_failure_type':type(exc).__name__}
                current.save(update_fields=['status','last_probe','last_error','details'])
                if not approval_still_current(locked,current,now) or explicit_access_denial(exc):
                    JobSource.objects.filter(pk=locked.pk).update(enabled=False,distribution_permitted=False,last_error=type(exc).__name__)
                    return 'approval_not_retained'
                JobSource.objects.filter(pk=locked.pk).update(last_error=type(exc).__name__)
                return 'approval_retained_on_error'
            counts[write(record_failure)]+=1
            counts['failed']+=1
    checkpoint()
    event = write(lambda: MaintenanceRun.objects.create(task=TASK,status='partial' if counts['failed'] or counts['deferred_scan'] or counts['cleanup_deferred'] else 'success',
        finished_at=timezone.now(),details={'policy_version':POLICY_VERSION,'counts':dict(counts),'errors':errors}))
    return {'policy_version':POLICY_VERSION,**dict(counts),'publisher_scope':publisher_report,'qualification_errors':errors,'run_id':event.pk}


def status():
    """Dashboard-safe aggregate status; no credentials or private URLs exposed."""
    from django.db.models import Count
    approved = JobSource.objects.filter(
        enabled=True, distribution_permitted=True, terms_checked_at__isnull=False,
        access_method__in=list(PUBLIC_API_POLICIES),
    ).count()
    licensed_approved = JobSource.objects.filter(
        enabled=True, distribution_permitted=True, terms_checked_at__isnull=False,
        access_method=licensed.PROVIDER,
    ).count()
    lifecycle = dict(SourceEvidence037.objects.order_by().values("status").annotate(n=Count("pk")).values_list("status", "n"))
    return {
        "policy_version": POLICY_VERSION,
        "automatic_public_api_sources": approved,
        "licensed_sources": licensed_approved,
        "discovery_only_sources": lifecycle.get("discovery_only", 0),
        "degraded_sources": lifecycle.get("degraded", 0),
        "owner_disabled_sources": lifecycle.get("disabled", 0),
        "manual_approval_required": 0,
        "source_lifecycle": lifecycle,
    }
