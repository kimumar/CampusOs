"""Django runtime tests; execute on the owner Windows/Django environment."""
from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from .models import HostSupervisorLeaseM17, OperationRun
from .host_supervision_m17 import acquire_host_lease, acquire_global_supervisor_lease, assert_host_fence, release_lease
from .task_control_m07 import claim, track, TaskStop, complete_claim, release_claim


class HostSupervisionM17RuntimeTests(TestCase):
    def test_single_host_process_owns_lease_and_other_process_is_refused(self):
        now=timezone.now();host='a'*64
        first=acquire_host_lease(host,'1'*32,1001,now,90)
        self.assertIsNotNone(first)
        self.assertIsNone(acquire_host_lease(host,'2'*32,1002,now,90))
        self.assertTrue(assert_host_fence(host,first.fencing_token,now))

    def test_expired_lease_takeover_increments_fence(self):
        now=timezone.now();host='b'*64
        first=acquire_host_lease(host,'1'*32,1001,now,90)
        second=acquire_host_lease(host,'2'*32,1002,now+timedelta(seconds=91),90)
        self.assertGreater(second.fencing_token,first.fencing_token)
        with self.assertRaises(RuntimeError):assert_host_fence(host,first.fencing_token,now+timedelta(seconds=92))

    def test_global_supervisor_lease_is_single_writer(self):
        now=timezone.now();a='a'*64;b='b'*64
        self.assertIsNotNone(acquire_global_supervisor_lease(a,'1'*32,1001,now,90))
        self.assertIsNone(acquire_global_supervisor_lease(b,'2'*32,1002,now,90))

    @override_settings(CW_M17_HOST_FENCING_REQUIRED=True)
    def test_multi_host_claims_fail_closed_without_postgresql(self):
        from django.db import connection
        if connection.vendor == 'postgresql':
            self.skipTest('SQLite-only fail-closed assertion')
        now=timezone.now()
        self.assertIsNone(claim('opportunity_discovery',now,'lease-no-postgres'))

    def test_operation_claim_has_monotonic_fencing_token(self):
        now=timezone.now()
        first=claim('opportunity_discovery',now,'lease-a')
        self.assertIsNotNone(first)
        token=first.lease_fencing_token
        OperationRun.objects.filter(pk=first.pk).update(lease_until=now-timedelta(seconds=1))
        second=claim('opportunity_discovery',now+timedelta(seconds=1),'lease-b')
        self.assertGreater(second.lease_fencing_token,token)
        with self.assertRaises(TaskStop):
            with track('opportunity_discovery','lease-a',token):
                pass

    def test_release_requires_exact_owner_and_fence(self):
        now=timezone.now();host='c'*64;instance='3'*32
        row=acquire_host_lease(host,instance,1003,now,90)
        self.assertFalse(release_lease('host:'+host,host,'4'*32,row.lease_id,row.fencing_token,now))
        self.assertTrue(release_lease('host:'+host,host,instance,row.lease_id,row.fencing_token,now))


    def test_complete_claim_requires_current_host_fence(self):
        now=timezone.now();host='d'*64
        host_lease=acquire_host_lease(host,'6'*32,1006,now,90)
        row=OperationRun.objects.create(task='operational_event_aggregation',next_due=now,lease_id='lease-c',
            lease_until=now+timedelta(minutes=5),lease_fencing_token=1,lease_host=host,
            lease_host_fencing_token=host_lease.fencing_token)
        from .worker_receipts_r111 import start_receipt,mark_returned,mark_started
        receipt=start_receipt(row,now);mark_started(receipt.pk);mark_returned(receipt.pk,{'interval':60,'summary':{'done':1}})
        result=complete_claim(row,'lease-c',finished=timezone.now(),interval=60,summary={'done':1})
        self.assertTrue(result)
        row.refresh_from_db();self.assertEqual(row.lease_id,'');self.assertIsNotNone(row.last_success)

    def test_lost_host_fence_does_not_release_worker_lease(self):
        now=timezone.now();host='e'*64
        host_lease=acquire_host_lease(host,'7'*32,1007,now,90)
        row=OperationRun.objects.create(task='m17_test_release',next_due=now,lease_id='lease-d',
            lease_until=now+timedelta(minutes=5),lease_fencing_token=1,lease_host=host,
            lease_host_fencing_token=host_lease.fencing_token)
        HostSupervisorLeaseM17.objects.filter(pk=host_lease.pk).update(lease_until=now-timedelta(seconds=1))
        self.assertFalse(release_claim(row,'lease-d',next_due=now+timedelta(seconds=30)))
        row.refresh_from_db();self.assertEqual(row.lease_id,'lease-d')
