"""Installation-only Django test runner. Never redirect a real worker's lock.

Selected explicitly by manage.py test, not by production settings. The override
exists only while the serial test suite runs against Django's in-memory test DB.
"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.db import connections
from django.test.runner import DiscoverRunner


class InstallationTestRunner(DiscoverRunner):
    def run_suite(self, suite, **kwargs):
        # run_suite is called after Django setup_databases. Refuse any live,
        # file-backed, remote or multi-database configuration rather than
        # weakening the production checkpoint. The installer uses SQLite.
        if self.parallel not in (0, 1) or set(connections) != {'default'}:
            raise RuntimeError('Installer tests require one serial SQLite test database.')
        connection = connections['default']
        if connection.vendor != 'sqlite' or connection.settings_dict['NAME'] not in (
            ':memory:', 'file:memorydb_default?mode=memory&cache=shared'
        ):
            raise RuntimeError('Installer tests require Django in-memory test database.')
        # Django's test environment sets DEBUG=False. Allow only the existing
        # test-email fallback, scoped to this verified in-memory suite. Never
        # use a live Brevo key or send external email from installer tests.
        if settings.EMAIL_BACKEND != 'django.core.mail.backends.locmem.EmailBackend':
            raise RuntimeError('Installer tests require in-memory email delivery.')
        if os.environ.get('BREVO_API_KEY', '').strip():
            raise RuntimeError('Installer tests must not inherit a live Brevo key.')
        # Never change LOCALAPPDATA, remove the actual maintenance lock,
        # mock checkpoint itself, or disable database-backed stop requests.
        with TemporaryDirectory(prefix='cw05611b-test-lock-') as directory:
            lock = Path(directory) / 'maintenance.lock'
            with patch('accounts.worker_run056y.maintenance_lock_path', return_value=lock):
                with patch.dict(os.environ, {'CAMPUSOS_TEST_EMAIL_FALLBACK': '1'}):
                    return super().run_suite(suite, **kwargs)
