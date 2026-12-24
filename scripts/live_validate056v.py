"""Run against the already-backed-up local database, with saved runtime settings."""
import json, os, sys
from pathlib import Path
profile=Path(sys.argv[1]); db=Path(sys.argv[2]).resolve(); cfg=json.loads(profile.read_text(encoding='utf-8-sig'))
for k in list(os.environ):
    if k.startswith(('DJANGO_','CW_','CWIC_','CAMPUS_WALK_','PAYSTACK_','EMAIL_','PASSWORD_RESET_','GOOGLE_','APPLE_','FCM_','FIREBASE_','CORS_')) or k in {'DEFAULT_FROM_EMAIL','FRONTEND_URL','DATABASE_URL','HIMALAYAS_API_KEY','CAREERJET_API_KEY'}:os.environ.pop(k,None)
os.environ.update({str(k):str(v) for k,v in cfg['env'].items()})
os.environ['DJANGO_SETTINGS_MODULE']='config.settings';os.environ['CW_LIVE_ACTIVATION_FILE']=str(cfg['activation'])
backend=Path(cfg['root']).resolve()/'backend';os.chdir(backend);sys.path[:0]=[str(Path(cfg['launcher']).resolve().parent),str(backend)]
import django;django.setup()
from django.conf import settings
from django.core.management import call_command
from django.db import connection,connections
from django.urls import resolve,Resolver404
from django.apps import apps
try:
    if connection.vendor!='sqlite' or Path(connection.settings_dict['NAME']).resolve()!=db:raise RuntimeError('Unexpected database')
    if not settings.DEBUG or not apps.is_installed('cwic'):raise RuntimeError('Local runtime or CWIC registry is invalid')
    full=bool(settings.CWIC_CANDIDATE_ENABLED); expected=cfg['env'].get('CWIC_CANDIDATE_ENABLED','0')=='1'
    if full!=expected or bool(settings.CW_TRUST_ENABLED)!=(expected and cfg['env'].get('CW_TRUST_ENABLED','0')=='1'):raise RuntimeError('Global CWIC or Trust setting changed')
    if full or settings.CW_OPPORTUNITIES_ENABLED:resolve('/api/v1/cwic/opportunities/')
    if full:resolve('/api/v1/cwic/connect/membership/')
    if not full:
        try:resolve('/api/v1/cwic/circles/')
        except Resolver404:pass
        else:raise RuntimeError('Unrelated CWIC route unexpectedly mounted')
    for route in ('/control/jobs/','/control/boards/growth/','/control/opportunities/status/','/control/opportunities/','/control/opportunities/publishers/','/control/workers/','/privacy/','/terms/'):
        resolve(route)
    call_command('migrate',interactive=False,verbosity=1)
    call_command('check',verbosity=1)
    call_command('cwic_opportunity_bootstrap056aa',verbosity=1)
    call_command('cwic_opportunity_status056',verbosity=1)
    print('LOCAL_DATABASE_AND_ROUTE_CHECKS_PASS')
finally:connections.close_all()
