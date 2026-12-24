"""Native ORM/transaction regressions, using synthetic isolated test data only."""
from datetime import timedelta
from django.db import transaction, connection, close_old_connections
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from campus_gigs.models import LegacyWorkerFenceR98, MaintenanceRun
from campus_gigs.legacy_fence_r98 import new_generation, assert_generation, worker_lock
from accounts.worker_run056y import WorkerStop
from .worker_write_fence_r110 import writer_scope
from .worker_lock_m07 import cycle_lock
from .task_control_m07 import claim, track, TaskStop
from .models import OperationRun

@override_settings(CW_M17_HOST_FENCING_REQUIRED=False)
class WorkerFenceR110(TransactionTestCase):
    def test_ordinary_orm_write_rejects_stale_generation(self):
        epoch=new_generation('autopilot')
        new_generation('autopilot')
        with writer_scope(lambda:assert_generation('autopilot',epoch,write=True)):
            with self.assertRaises(WorkerStop):MaintenanceRun.objects.create(task='m3-stale')
        self.assertFalse(MaintenanceRun.objects.filter(task='m3-stale').exists())
    def test_atomic_rollback_on_generation_loss(self):
        epoch=new_generation('gigs')
        with writer_scope(lambda:assert_generation('gigs',epoch,write=True)):
            with self.assertRaises(WorkerStop):
                with transaction.atomic():
                    MaintenanceRun.objects.create(task='m3-rollback')
                    LegacyWorkerFenceR98.objects.filter(pk='gigs').update(generation=epoch+1)
                    MaintenanceRun.objects.create(task='m3-rollback')
        self.assertFalse(MaintenanceRun.objects.filter(task='m3-rollback').exists())
        self.assertEqual(LegacyWorkerFenceR98.objects.get(pk='gigs').generation,epoch)
    def test_task_expiry_blocks_unadorned_orm_insert(self):
        row=claim('m3-test',timezone.now(),'m3-lease')
        self.assertIsNotNone(row)
        with self.assertRaises(TaskStop):
            with track(row.task,'m3-lease',row.lease_fencing_token):
                OperationRun.objects.filter(pk=row.pk).update(lease_until=timezone.now()-timedelta(seconds=1))
                MaintenanceRun.objects.create(task='m3-expired')
        self.assertFalse(MaintenanceRun.objects.filter(task='m3-expired').exists())
    def test_legacy_family_generations_independent_and_reentrant(self):
        with cycle_lock() as first:
            self.assertTrue(first)
            before=LegacyWorkerFenceR98.objects.get(pk='autopilot').generation
            with cycle_lock() as second:self.assertTrue(second)
            self.assertEqual(LegacyWorkerFenceR98.objects.get(pk='autopilot').generation,before)
            with worker_lock() as gigs:
                self.assertTrue(gigs)
                MaintenanceRun.objects.create(task='m3-nested-families')
        self.assertTrue(MaintenanceRun.objects.filter(task='m3-nested-families').exists())
    def test_postgres_replacement_waits_for_fenced_transaction(self):
        if connection.vendor!='postgresql':self.skipTest('PostgreSQL row lock concurrency test')
        from threading import Thread, Event
        epoch=new_generation('gigs');entered=Event();finished=Event();errors=[]
        def replace():
            try:
                close_old_connections();entered.set();new_generation('gigs');finished.set()
            except BaseException as exc:errors.append(exc);finished.set()
            finally:close_old_connections()
        thread=None
        try:
            with writer_scope(lambda:assert_generation('gigs',epoch,write=True)):
                with transaction.atomic():
                    MaintenanceRun.objects.create(task='m3-first')
                    thread=Thread(target=replace,daemon=True);thread.start()
                    self.assertTrue(entered.wait(5));self.assertFalse(finished.wait(.25))
            self.assertTrue(finished.wait(5));self.assertFalse(errors)
            with writer_scope(lambda:assert_generation('gigs',epoch,write=True)):
                with self.assertRaises(WorkerStop):MaintenanceRun.objects.create(task='m3-stale-after')
            self.assertFalse(MaintenanceRun.objects.filter(task='m3-stale-after').exists())
        finally:
            if thread:thread.join(5)
    @override_settings(CW_M17_HOST_FENCING_REQUIRED=True)
    def test_legacy_families_refuse_missing_required_host_epoch(self):
        with self.assertRaises(WorkerStop):
            with cycle_lock():pass
        with self.assertRaises(WorkerStop):
            with worker_lock():pass
