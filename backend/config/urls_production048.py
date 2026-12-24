from django.urls import path
from django.http import JsonResponse
from django.db import connection
from .urls import urlpatterns as existing


def health(request):
    if request.method not in ('GET','HEAD'):
        return JsonResponse({'status':'method_not_allowed'},status=405)
    try:
        with connection.cursor() as cur:cur.execute('SELECT 1');cur.fetchone()
    except Exception:
        return JsonResponse({'status':'unavailable'},status=503)
    return JsonResponse({'status':'ok','release':'048.1'})

urlpatterns=[path('health048/',health)]+list(existing)
