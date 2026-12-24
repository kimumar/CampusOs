"""Explicit production settings: activate only after HTTPS and proxy verification."""
from .settings import *
import os
from urllib.parse import urlsplit
from django.core.exceptions import ImproperlyConfigured
if DEBUG or not os.environ.get('DJANGO_SECRET_KEY') or len(SECRET_KEY)<50 or len(set(SECRET_KEY))<5 or SECRET_KEY.startswith('django-insecure'):
    raise ImproperlyConfigured('Production requires DEBUG off and a strong environment secret.')
if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS or urlsplit(CAMPUS_WALK_PUBLIC_URL).scheme!='https' or not urlsplit(CAMPUS_WALK_PUBLIC_URL).hostname:
    raise ImproperlyConfigured('Explicit allowed hosts and public HTTPS URL required.')
if os.environ.get('CAMPUS_WALK_HTTPS_CONFIRMED')!='1':
    raise ImproperlyConfigured('Confirm HTTPS before activating HSTS.')
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_HSTS_SECONDS=int(os.environ.get('CAMPUS_WALK_HSTS_SECONDS','3600'))
if SECURE_HSTS_SECONDS<=0:raise ImproperlyConfigured('Positive HSTS duration required')
SECURE_HSTS_INCLUDE_SUBDOMAINS=False
SECURE_HSTS_PRELOAD=False
SECURE_PROXY_SSL_HEADER=('HTTP_X_FORWARDED_PROTO','https') if os.environ.get('CAMPUS_WALK_TRUSTED_PROXY')=='1' else None
CORS_ALLOW_ALL_ORIGINS=False
