from datetime import timedelta
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from accounts.models import StudentUser
from campus_gigs.models import MaintenanceRun
from campus_gigs.legacy_fence_r98 import new_generation, assert_generation
from .worker_write_fence_r110 import writer_scope
from .task_control_m07 import claim,track,control,complete_claim,release_claim
from .worker_receipts_r111 import receipt_query
from .models import OperationRun

@override_settings(CW_M17_HOST_FENCING_REQUIRED=False,CW_TRUST_ENABLED=False,CW_TRUST_REQUIRED=False,CW_OWNER_MFA_REQUIRED=False)
class AuditR113(TransactionTestCase):
    def test_fenced_orm_insert_and_bulk_return_ids(self):
        generation=new_generation('gigs')
        with writer_scope(lambda:assert_generation('gigs',generation,write=True)):
            one=MaintenanceRun.objects.create(task='r113-single')
            many=MaintenanceRun.objects.bulk_create([MaintenanceRun(task='r113-bulk') for _ in range(3)])
        self.assertTrue(one.pk);self.assertTrue(all(r.pk for r in many));self.assertEqual(MaintenanceRun.objects.filter(task='r113-bulk').count(),3)
    def test_returned_claim_recovers_without_reexecution(self):
        row=claim('student_retention_push_m08',timezone.now(),'first')
        with track(row.task,row.lease_id,row.lease_fencing_token) as outcome:outcome.update(summary={'sent':1},interval=60)
        OperationRun.objects.filter(pk=row.pk).update(lease_until=timezone.now()-timedelta(seconds=1))
        self.assertIsNone(claim(row.task,timezone.now(),'second'))
        self.assertEqual(receipt_query(row).get().status,'success')
        row.refresh_from_db();self.assertFalse(row.lease_id);self.assertTrue(row.last_success)
    def test_returned_partial_does_not_set_success(self):
        row=claim('r113-partial',timezone.now(),'first')
        with track(row.task,row.lease_id,row.lease_fencing_token) as outcome:outcome.update(summary={'failed':1},interval=60)
        self.assertTrue(complete_claim(row,row.lease_id,finished=timezone.now(),interval=60,summary={'failed':1}))
        self.assertEqual(receipt_query(row).get().status,'partial');row.refresh_from_db();self.assertIsNone(row.last_success)
    def test_unknown_requires_owner_acknowledgement(self):
        row=claim('r113-unknown',timezone.now(),'first')
        try:
            with track(row.task,row.lease_id,row.lease_fencing_token):raise RuntimeError('uncertain synthetic')
        except RuntimeError:pass
        self.assertTrue(release_claim(row,row.lease_id,next_due=timezone.now(),outcome='failed'))
        self.assertIsNone(claim(row.task,timezone.now(),'second'))
        owner=StudentUser.objects.create_superuser('r113-owner@example.test','SyntheticPassword!113')
        with self.assertRaises(ValueError):control(owner,row.task,'start',{row.task:(60,None)})
        control(owner,row.task,'start',{row.task:(60,None)},reviewed=True)
        self.assertIsNotNone(claim(row.task,timezone.now(),'second'))
