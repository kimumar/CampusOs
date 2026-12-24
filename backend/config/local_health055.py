from django.conf import settings
from django.http import JsonResponse, Http404
import os
from django.views.decorators.http import require_GET

@require_GET
def local_health(request):
    if not settings.DEBUG: raise Http404
    response=JsonResponse({'service':'campus-walk-local','status':'ok'})
    response['Cache-Control']='no-store'
    return response


@require_GET
def local_readiness056(request):
    # Deliberately local-debug only. Never disclose schema details or credentials.
    if not settings.DEBUG or os.environ.get('CW_LOCAL_EXPLICIT_HOSTS') != '1':
        raise Http404
    ready = False
    try:
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            ready = cursor.fetchone() == (1,)
        executor = MigrationExecutor(connection)
        executor.loader.check_consistent_history(connection)
        ready = ready and not executor.migration_plan(executor.loader.graph.leaf_nodes())
        from django.apps import apps
        from cwic.models import Department, PaymentReversal055k, OpportunitySource
        ready = ready and apps.is_installed('cwic')
        ready = ready and Department._meta.app_label == 'cwic'
        ready = ready and PaymentReversal055k._meta.app_label == 'cwic'
        ready = ready and OpportunitySource._meta.app_label == 'cwic'
    except Exception:
        ready = False
    response = JsonResponse({'service': 'campus-walk-local', 'release': '056.08A', 'full_cwic':bool(settings.CWIC_CANDIDATE_ENABLED), 'trust_enabled':bool(settings.CW_TRUST_ENABLED), 'opportunities_enabled':bool(settings.CWIC_CANDIDATE_ENABLED or settings.CW_OPPORTUNITIES_ENABLED),
                             'status': 'ready' if ready else 'blocked'}, status=200 if ready else 503)
    # Only a direct loopback request gets the process-bound identity evidence.
    if request.META.get('REMOTE_ADDR') in ('127.0.0.1','::1'):
        from pathlib import Path
        from django.db import connection
        from .runtime_database_m08 import matches_sqlite_connection
        try:db_matches=matches_sqlite_connection(connection,Path(settings.BASE_DIR)/'local_dev.sqlite3')
        except Exception:db_matches=False
        import json
        body=json.loads(response.content)
        body.update({'runtime_database_matches':db_matches,'listener_pid':os.getpid()})
        response=JsonResponse(body,status=response.status_code)
    response['Cache-Control'] = 'no-store'
    return response
