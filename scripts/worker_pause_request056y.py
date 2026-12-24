"""Request safe worker checkpoints against the verified local Campus Walk SQLite DB only."""
import argparse
import json
import os
from pathlib import Path
import sys
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=240)
    args = parser.parse_args()
    backend = args.backend.resolve(strict=True)
    if not (backend / "manage.py").is_file():
        print(json.dumps({"status": "refused", "reason": "backend manage.py missing"}))
        return 4
    database_url = os.environ.get("DATABASE_URL", "")
    settings_module = os.environ.get("DJANGO_SETTINGS_MODULE", "config.settings")
    active_runtime = Path(os.environ.get("LOCALAPPDATA", "")) / "CampusWalk-LiveRuntime" / "active.json"
    if (database_url and not database_url.lower().startswith("sqlite:")) or os.environ.get("CW_DB_HOST") or os.environ.get("CAMPUS_WALK_PRODUCTION_SECURITY") == "1" or settings_module != "config.settings" or active_runtime.is_file():
        print(json.dumps({"status": "defer_to_natural_completion", "reason": "runtime or database identity is not proven local"}))
        return 3
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("DJANGO_DEBUG", "1")
    os.environ.setdefault("DJANGO_SECRET_KEY", "campus-walk-local-testing-only")
    os.environ.setdefault("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")
    sys.path.insert(0, str(backend))
    try:
        import django
        django.setup()
        from django.db import close_old_connections
        from django.utils import timezone
        from campus_gigs.models import MaintenanceRun
        run_tasks = ("cw056y_run_daily", "cw056y_run_weekly", "cw056y_run_autopilot")

        def active_runs():
            return list(MaintenanceRun.objects.filter(
                task__in=run_tasks, status="running", finished_at__isnull=True
            ).order_by("pk"))

        requested = []
        deadline = time.monotonic() + max(15, min(args.timeout, 900))
        while True:
            close_old_connections()
            active = active_runs()
            if not active:
                print(json.dumps({"status": "paused", "requested": requested, "active": []}))
                return 0
            now = timezone.now()
            for run in active:
                exists = MaintenanceRun.objects.filter(task="cw056y_stop", details__run_id=run.pk).exists()
                if exists:
                    continue
                kind = run.task.rsplit("_", 1)[-1]
                row = MaintenanceRun.objects.create(
                    task="cw056y_stop", status="requested", finished_at=now,
                    details={"run_id": run.pk, "worker": kind, "action": "stop", "source": "installer"},
                )
                requested.append({"run_id": run.pk, "request_id": row.pk, "worker": kind})
            if time.monotonic() >= deadline:
                active = active_runs()
                print(json.dumps({"status": "timeout", "requested": requested, "active_run_ids": [r.pk for r in active]}))
                return 2
            time.sleep(1.0)
    except Exception as exc:
        print(json.dumps({"status": "error", "error_type": type(exc).__name__}))
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
