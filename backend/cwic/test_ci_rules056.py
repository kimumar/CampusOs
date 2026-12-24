import unittest
from .ci_rules056 import validate_environment,validate_database,synthetic_environment,SQLITE,POSTGRES

class CiRulesTests(unittest.TestCase):
    def setUp(self):self.env={'CW_CI_SYNTHETIC':'1','DJANGO_DEBUG':'1','DJANGO_SETTINGS_MODULE':'config.settings'}
    def test_memory_default(self):
        self.assertEqual(validate_environment(self.env),SQLITE)
        validate_database({'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'},SQLITE)
    def test_reject_non_ci_url(self):
        for url in ('sqlite:///live.sqlite3','postgresql://cw_ci:synthetic_ci_only@localhost/cw_ci',POSTGRES+'?options=-csearch_path=other',''):
            with self.assertRaises(RuntimeError):validate_environment(self.env|{'DATABASE_URL':url})
    def test_authorization(self):
        for k in self.env:
            with self.assertRaises(RuntimeError):validate_environment(self.env|{k:'other'})
    def test_database_fence(self):
        good={'ENGINE':'django.db.backends.postgresql','HOST':'127.0.0.1','PORT':5432,'NAME':'cw_ci','USER':'cw_ci','PASSWORD':'synthetic_ci_only'}
        validate_database(good,POSTGRES)
        for k in good:
            with self.assertRaises(RuntimeError):validate_database(good|{k:'other'},POSTGRES)
        with self.assertRaises(RuntimeError):validate_database(good|{'OPTIONS':{'service':'live'}},POSTGRES)
        with self.assertRaises(RuntimeError):validate_database({'ENGINE':'django.db.backends.sqlite3','NAME':'local_dev.sqlite3'},SQLITE)

    def test_synthetic_environment_removes_provider_secrets_and_strict_flags(self):
        env = self.env | {'DATABASE_URL': POSTGRES, 'PATH': '/test/bin',
                          'PAYSTACK_SECRET_KEY': 'fake-provider-secret', 'EMAIL_HOST': 'live.invalid',
                          'CW_OWNER_MFA_REQUIRED': '1', 'PGSERVICE': 'live',
                          'CW_TRUST_REQUIRED': '1', 'DJANGO_SECRET_KEY': 'live-fixture'}
        result = synthetic_environment(env)
        self.assertEqual(result['DATABASE_URL'], POSTGRES)
        self.assertEqual(result['CW_TRUST_REQUIRED'], '0')
        self.assertEqual(result['CW_TRUST_ENABLED'], '1')
        self.assertEqual(result['CWIC_CANDIDATE_ENABLED'], '1')
        self.assertEqual(result['EMAIL_BACKEND'], 'django.core.mail.backends.locmem.EmailBackend')
        self.assertEqual(result['PATH'], '/test/bin')
        for key in ('PAYSTACK_SECRET_KEY', 'EMAIL_HOST', 'CW_OWNER_MFA_REQUIRED', 'PGSERVICE'):
            self.assertNotIn(key, result)
        self.assertNotEqual(result['DJANGO_SECRET_KEY'], env['DJANGO_SECRET_KEY'])
    def test_synthetic_environment_refuses_live_before_sanitizing(self):
        with self.assertRaises(RuntimeError):
            synthetic_environment(self.env | {'DATABASE_URL': 'sqlite:///real.sqlite3'})
