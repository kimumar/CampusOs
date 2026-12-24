"""Linux/Compose settings; existing development settings are untouched."""
import os
from django.core.exceptions import ImproperlyConfigured
from .production_contract048 import validate
try:
    contract=validate(os.environ)
    from .launch_contract_m08 import validate_launch
    validate_launch(os.environ)
except ValueError as exc:
    raise ImproperlyConfigured(str(exc)) from None
from .settings import *  # noqa: F403
from pathlib import Path
DEBUG=False
ALLOWED_HOSTS=contract['allowed_hosts']
DATABASES={'default':{'ENGINE':'django.db.backends.postgresql','NAME':os.environ['CW_DB_NAME'],'USER':os.environ['CW_DB_USER'],'PASSWORD':os.environ['CW_DB_PASSWORD'],'HOST':os.environ['CW_DB_HOST'],'PORT':os.environ.get('CW_DB_PORT','5432'),'CONN_MAX_AGE':60,'CONN_HEALTH_CHECKS':True,'OPTIONS':{'sslmode':os.environ.get('CW_DB_SSLMODE','require'),'connect_timeout':10}}}
STATIC_ROOT=Path(os.environ.get('CW_STATIC_ROOT','/srv/static'))
STATIC_URL='/static/'
MEDIA_ROOT=Path(os.environ.get('CW_MEDIA_ROOT','/srv/media'))
SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO','https')
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_HSTS_SECONDS=3600
SECURE_HSTS_INCLUDE_SUBDOMAINS=False
SECURE_HSTS_PRELOAD=False
SECURE_CONTENT_TYPE_NOSNIFF=True
X_FRAME_OPTIONS='DENY'
CORS_ALLOW_ALL_ORIGINS=False
CSRF_TRUSTED_ORIGINS=[os.environ['CAMPUS_WALK_PUBLIC_URL'].rstrip('/'),os.environ['FRONTEND_URL'].rstrip('/')]
CORS_ALLOWED_ORIGINS=[os.environ['FRONTEND_URL'].rstrip('/')]
PASSWORD_RESET_PUBLIC_BASE_URL=os.environ['CAMPUS_WALK_PUBLIC_URL'].rstrip('/')
# Shared DB cache prevents per-Gunicorn-worker throttle fragmentation. Migrate and createcachetable at deployment.
CACHES={'default':{'BACKEND':'django.core.cache.backends.db.DatabaseCache','LOCATION':'cw048_cache','TIMEOUT':300}}

ROOT_URLCONF="config.urls_production048"
