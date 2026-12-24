"""Requires full Django runtime. No OS or external provider actions."""
from django.test import TestCase,override_settings
from django.utils import timezone
from accounts.models import StudentUser
from .task_control_m07 import control,claim,track,checkpoint_task,paused,TaskStop,release_claim
from .models import OperationRun
from campus_gigs.models import MaintenanceRun

@override_settings(CW_TRUST_ENABLED=False)
class TaskControlRuntime(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('synthetic-owner@example.test','SyntheticOnlyM07!')
        self.student=StudentUser.objects.create_user('synthetic-student@example.test','SyntheticOnlyM07!',email_verified=True)
        self.name='opportunity_discovery';self.cfg={self.name:(900,None),'finance':(3600,None)}
    def test_pause_resume_and_authorization(self):
        with self.assertRaises(PermissionError):control(self.student,self.name,'pause',self.cfg)
        with self.assertRaises(ValueError):control(self.owner,'finance','pause',self.cfg)
        control(self.owner,self.name,'pause',self.cfg);self.assertTrue(paused(self.name));self.assertIsNone(claim(self.name,timezone.now(),'a'))
        control(self.owner,self.name,'resume',self.cfg);self.assertFalse(paused(self.name));self.assertIsNotNone(claim(self.name,timezone.now(),'b'));self.assertIsNone(claim(self.name,timezone.now(),'c'))
    def test_stop_targets_only_claim(self):
        row=claim(self.name,timezone.now(),'a');self.assertIsNotNone(row)
        with self.assertRaises(TaskStop):
            with track(self.name,'a'):
                control(self.owner,self.name,'stop',self.cfg);checkpoint_task()
        self.assertTrue(release_claim(row,'a',next_due=timezone.now()))
        self.assertEqual(MaintenanceRun.objects.filter(task='cw_m07_handler_run').latest('pk').status,'review_required')
        self.assertIsNone(claim(self.name,timezone.now(),'b'))
        control(self.owner,self.name,'start',self.cfg,reviewed=True)
        self.assertIsNotNone(claim(self.name,timezone.now(),'b'))
        with track(self.name,'b'):checkpoint_task()

    def test_maintenance_lock_blocks_control(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as directory:
            lock=Path(directory)/'maintenance.lock'
            lock.touch()
            with patch('accounts.worker_run056y.maintenance_lock_path', return_value=lock):
                with self.assertRaisesRegex(ValueError,'Installation maintenance active'):
                    control(self.owner,self.name,'pause',self.cfg)
        self.assertFalse(paused(self.name))

    def test_expired_claim_cannot_mark_success(self):
        from datetime import timedelta
        self.assertIsNotNone(claim(self.name,timezone.now(),'expired'))
        with self.assertRaises(TaskStop):
            with track(self.name,'expired'):
                OperationRun.objects.filter(task=self.name).update(lease_until=timezone.now()-timedelta(seconds=1))
        self.assertIsNone(claim(self.name,timezone.now(),'replacement'))
        self.assertEqual(MaintenanceRun.objects.filter(task='cw_m07_handler_run',details__lease='expired').get().status,'review_required')
