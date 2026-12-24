"""Installer-only cooperative worker pause helpers; never terminate processes."""
from django.db import transaction
from django.utils import timezone
from campus_gigs.models import MaintenanceRun

WORKER_RUN_TASKS = {
    "daily": "cw056y_run_daily",
    "weekly": "cw056y_run_weekly",
    "autopilot": "cw056y_run_autopilot",
}


def active_worker_runs():
    return list(MaintenanceRun.objects.filter(
        task__in=tuple(WORKER_RUN_TASKS.values()),
        status="running",
        finished_at__isnull=True,
    ).order_by("pk"))


@transaction.atomic
def request_cooperative_stops():
    """Create one stop request per currently active tracked Campus Walk worker."""
    now = timezone.now()
    requested = []
    for run in active_worker_runs():
        exists = MaintenanceRun.objects.filter(
            task="cw056y_stop", details__run_id=run.pk
        ).exists()
        if exists:
            continue
        kind = next((key for key, task in WORKER_RUN_TASKS.items() if task == run.task), "unknown")
        row = MaintenanceRun.objects.create(
            task="cw056y_stop",
            status="requested",
            finished_at=now,
            details={"run_id": run.pk, "worker": kind, "action": "stop", "source": "installer"},
        )
        requested.append({"run_id": run.pk, "worker": kind, "request_id": row.pk})
    return requested
