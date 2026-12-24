"""Fresh process tests avoid mutating configured Django settings or using real credentials."""
import os,subprocess,sys,unittest
from pathlib import Path

class ProductionSettingsTests(unittest.TestCase):
    def test_explicit_security_cannot_be_overridden_by_legacy_switches(self):
        env={k:v for k,v in os.environ.items() if k in {'PATH','SYSTEMROOT','WINDIR','PYTHONPATH','LANG','LC_ALL','LD_LIBRARY_PATH'}}
        env.update(DJANGO_DEBUG='0',DJANGO_SECRET_KEY='synthetic-only-056c-'+''.join(str(i%10) for i in range(80)),CAMPUS_WALK_PRODUCTION_SECURITY='1',CAMPUS_WALK_HSTS_SECONDS='3600',DJANGO_SECURE_SSL_REDIRECT='0',DJANGO_HSTS_SECONDS='0',DATABASE_URL='sqlite:///:memory:')
        result=subprocess.run([sys.executable,'-c','from config import settings as s; assert s.SECURE_SSL_REDIRECT and s.SECURE_HSTS_SECONDS==3600 and s.SESSION_COOKIE_SECURE and s.CSRF_COOKIE_SECURE'],cwd=Path(__file__).resolve().parents[1],env=env,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace')[:1000])

    def test_dev_origins_and_hosts_default_to_explicit_lists(self):
        env={k:v for k,v in os.environ.items() if k in {'PATH','SYSTEMROOT','WINDIR','PYTHONPATH','LANG','LC_ALL','LD_LIBRARY_PATH'}}
        env.update(DJANGO_DEBUG='1',DJANGO_ALLOWED_HOSTS='127.0.0.1,localhost',CORS_ALLOWED_ORIGINS='http://localhost:61653')
        result=subprocess.run([sys.executable,'-c','from config import settings as s; assert not s.CORS_ALLOW_ALL_ORIGINS and "*" not in s.ALLOWED_HOSTS and s.CORS_ALLOWED_ORIGINS == ["http://localhost:61653"]'],cwd=Path(__file__).resolve().parents[1],env=env,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace')[:1000])
