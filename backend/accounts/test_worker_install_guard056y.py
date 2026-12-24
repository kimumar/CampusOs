import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.test.runner import DiscoverRunner
from config.isolated_test_runner05611b import InstallationTestRunner
from . import worker_run056y as worker
from django.test import TestCase, override_settings
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from .brevo_mail import send_code
from campus_gigs.models import MaintenanceRun
from .worker_install_guard056y import active_worker_runs, request_cooperative_stops


class WorkerInstallGuard056yTests(TestCase):
    def test_only_active_campus_walk_runs_are_requested_once(self):
        daily = MaintenanceRun.objects.create(task="cw056y_run_daily", status="running")
        weekly = MaintenanceRun.objects.create(task="cw056y_run_weekly", status="running")
        finished = MaintenanceRun.objects.create(task="cw056y_run_autopilot", status="success", finished_at=None)
        unrelated = MaintenanceRun.objects.create(task="other_application_worker", status="running")

        first = request_cooperative_stops()
        second = request_cooperative_stops()

        self.assertEqual({row["run_id"] for row in first}, {daily.pk, weekly.pk})
        self.assertEqual(second, [])
        self.assertEqual(MaintenanceRun.objects.filter(task="cw056y_stop").count(), 2)
        self.assertEqual({row.pk for row in active_worker_runs()}, {daily.pk, weekly.pk})
        self.assertFalse(MaintenanceRun.objects.filter(task="cw056y_stop", details__run_id=finished.pk).exists())
        self.assertFalse(MaintenanceRun.objects.filter(task="cw056y_stop", details__run_id=unrelated.pk).exists())

    def test_existing_maintenance_lock_blocks_checkpoint(self):
        with TemporaryDirectory() as directory:
            lock = Path(directory) / 'maintenance.lock'
            with patch.object(worker, 'maintenance_lock_path', return_value=lock):
                worker.checkpoint()
                lock.write_text('installation', encoding='utf-8')
                with self.assertRaisesRegex(worker.WorkerStop, 'maintenance window'):
                    worker.checkpoint()
                self.assertTrue(lock.is_file())

    def test_owner_stop_remains_enforced_without_maintenance_lock(self):
        daily = MaintenanceRun.objects.create(task='cw056y_run_daily', status='running')
        request_cooperative_stops()
        token = worker.ACTIVE.set(daily)
        try:
            with TemporaryDirectory() as directory:
                with patch.object(worker, 'maintenance_lock_path', return_value=Path(directory) / 'absent.lock'):
                    with self.assertRaisesRegex(worker.WorkerStop, 'Owner requested'):
                        worker.checkpoint()
        finally:
            worker.ACTIVE.reset(token)

    def test_test_runner_isolates_only_path_and_restores_it_on_failure(self):
        with TemporaryDirectory() as directory:
            live_lock = Path(directory) / 'maintenance.lock'
            live_lock.write_text('real lock remains', encoding='utf-8')
            runner = InstallationTestRunner(parallel=1)
            def inspect_suite(*args, **kwargs):
                test_lock = worker.maintenance_lock_path()
                self.assertNotEqual(test_lock, live_lock)
                self.assertFalse(test_lock.exists())
                worker.checkpoint()
                self.assertTrue(live_lock.is_file())
                raise ValueError('synthetic failure')
            with patch.object(worker, 'maintenance_lock_path', return_value=live_lock):
                with patch.object(DiscoverRunner, 'run_suite', side_effect=inspect_suite):
                    with self.assertRaisesRegex(ValueError, 'synthetic failure'):
                        runner.run_suite(None)
                with self.assertRaisesRegex(worker.WorkerStop, 'maintenance window'):
                    worker.checkpoint()
            self.assertEqual(live_lock.read_text(encoding='utf-8'), 'real lock remains')

    def test_test_runner_rejects_non_test_database(self):
        from django.db import connections
        connection = connections['default']
        with patch.dict(connection.settings_dict, {'NAME': 'live.sqlite3'}):
            with self.assertRaisesRegex(RuntimeError, 'in-memory test database'):
                InstallationTestRunner(parallel=1).run_suite(None)

    @override_settings(DEBUG=False, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_installer_email_fallback_delivers_only_locally_and_restores_flag(self):
        runner = InstallationTestRunner(parallel=1)
        with patch.dict(os.environ, {'BREVO_API_KEY': '', 'CAMPUSOS_TEST_EMAIL_FALLBACK': ''}):
            with patch('accounts.brevo_mail.urlopen') as external:
                with self.assertRaises(ImproperlyConfigured):
                    send_code('synthetic@example.invalid', '123456')
                def inspect_suite(*args, **kwargs):
                    self.assertEqual(os.environ.get('CAMPUSOS_TEST_EMAIL_FALLBACK'), '1')
                    send_code('synthetic@example.invalid', '123456')
                    self.assertEqual(mail.outbox[-1].to, ['synthetic@example.invalid'])
                    self.assertIn('123456', mail.outbox[-1].body)
                    raise ValueError('synthetic suite failure')
                with patch.object(DiscoverRunner, 'run_suite', side_effect=inspect_suite):
                    with self.assertRaisesRegex(ValueError, 'synthetic suite failure'):
                        runner.run_suite(None)
                self.assertEqual(os.environ.get('CAMPUSOS_TEST_EMAIL_FALLBACK'), '')
                with self.assertRaises(ImproperlyConfigured):
                    send_code('synthetic@example.invalid', '123456')
                external.assert_not_called()

    def test_installer_email_runner_rejects_live_provider_credentials(self):
        with patch.dict(os.environ, {'BREVO_API_KEY': 'synthetic-not-a-real-key'}):
            with self.assertRaisesRegex(RuntimeError, 'live Brevo key'):
                InstallationTestRunner(parallel=1).run_suite(None)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend')
    def test_installer_email_runner_rejects_external_email_backend(self):
        with self.assertRaisesRegex(RuntimeError, 'in-memory email delivery'):
            InstallationTestRunner(parallel=1).run_suite(None)
