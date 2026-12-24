"""Run the affected academic acceptance module selection on disposable persistent SQLite.
Synthetic source telemetry is confined to its explicit test fixture; no provider calls.
"""
import os,re,sys,tempfile
from pathlib import Path

def main():
    root=Path(__file__).resolve().parents[1]
    backend=root/'backend'
    pattern=r'academic_m02_runtime|m18c_r138|m19[ab]_r14[01]|m20[ab]_r14[23]|m21[ab]_r14[46]|m22[abc]_r14[79]|m23[ab]_r15[356]|m24[ad]_r15[7]|m28a_native_r18[02]|class_delegate|r178_native|m44[ab]_r24[9]|m44a_pwa|retention_push|question_catalogue|career_integration|career_pipeline|student056|event_rules|m27c_r174'
    modules=[f'{app}.{p.stem}' for app in ('accounts','cwic','campus_gigs') for p in sorted((backend/app).glob('test_*.py')) if re.search(pattern,p.stem)]
    if len(sys.argv)>1:modules=sys.argv[1:]
    with tempfile.TemporaryDirectory(prefix='cw-r354-academic-') as temp:
        os.environ.update(DJANGO_DEBUG='1',DJANGO_SECRET_KEY='isolated-r354-test-only-secret-never-deploy',EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',DATABASE_URL='sqlite:///:memory:',CW_STATE_DIR=temp,CWIC_CANDIDATE_ENABLED='1',CW_TRUST_ENABLED='1',DJANGO_ALLOWED_HOSTS='localhost,127.0.0.1,testserver',DJANGO_SETTINGS_MODULE='config.settings')
        sys.path.insert(0,str(backend));os.chdir(backend)
        from django.conf import settings
        settings.DATABASES['default']['TEST']={'NAME':str(Path(temp)/'test.sqlite3')}
        import django
        django.setup()
        from django.core.management import call_command
        print('MODULES',modules,flush=True)
        call_command('test',*modules,interactive=False)

if __name__=='__main__':main()
