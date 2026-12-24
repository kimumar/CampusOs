"""Explicit test-only entrypoint; refuses live databases before settings load."""
import os,socket
from .ci_rules056 import synthetic_environment, validate_database


def main():
    clean = synthetic_environment(os.environ)
    url = clean['DATABASE_URL']
    os.environ.clear()
    os.environ.update(clean)
    from django.conf import settings
    config=settings.DATABASES['default']
    validate_database(config,url)
    if len(settings.DATABASES)!=1:raise RuntimeError('Unexpected database alias')
    if url.startswith('sqlite:'):
        settings.DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:','TEST':{'NAME':':memory:'}}}
    else:
        config['TEST']={'NAME':'test_cw_ci'}
    def denied(*a,**kw):raise OSError('Network disabled during synthetic regression')
    # psycopg uses native connections; the exact synthetic DSN above is mandatory.
    socket.socket.connect=denied;socket.socket.connect_ex=denied;socket.create_connection=denied;socket.getaddrinfo=denied
    settings.EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'
    import django;django.setup()
    from django.core.management import call_command
    failures=[]
    for label,args,kwargs in (
        ('system checks',('check',),{}),
        ('migration drift',('makemigrations',),{'check':True,'dry_run':True,'interactive':False}),
        ('regression',('test',),{'interactive':False,'verbosity':1}),
        ('explicit integration',('test','cwic.integration_checks','cwic.integration052','cwic.integration053','cwic.integration054','cwic.integration055d','cwic.integration055e','cwic.integration055f','cwic.integration055g','cwic.integration055h'),{'interactive':False,'verbosity':2}),
    ):
        try:call_command(*args,**kwargs)
        except (Exception,SystemExit) as exc:
            failures.append(label);print(f'FAILED: {label} ({type(exc).__name__})',flush=True)
    if failures:raise SystemExit('CI gates failed: '+', '.join(failures))
if __name__=='__main__':main()
