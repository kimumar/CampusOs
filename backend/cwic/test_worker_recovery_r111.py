"""Isolated native tests; no live network, scheduling, provider or payout operation."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from campus_gigs.models import MaintenanceRun
from .models import OperationRun, EventDelivery056, OperationalEventDay056
from .task_control_m07 import claim, track, complete_claim, release_claim, TaskStop
from .worker_receipts_r111 import receipt_query, CYCLE_HISTORY
from .recovery056 import begin_cycle, finish_cycle, cycle_health

@override_settings(CW_M17_HOST_FENCING_REQUIRED=False)
class WorkerRecoveryR111(TransactionTestCase):
    def test_claim_and_completion_receipt_atomic(self):
        row=claim('operational_event_aggregation',timezone.now(),'lease-1')
        self.assertEqual(receipt_query(row).get().status,'running')
        with track(row.task,row.lease_id,row.lease_fencing_token) as returned:returned.update(interval=60,summary={'done':1})
        self.assertEqual(receipt_query(row).get().status,'running')
        self.assertTrue(complete_claim(row,row.lease_id,finished=timezone.now(),interval=60,summary={'done':1}))
        receipt=receipt_query(row).get();self.assertEqual(receipt.status,'success')
        self.assertEqual(receipt.finished_at,OperationRun.objects.get(pk=row.pk).last_success)
        self.assertFalse(complete_claim(row,row.lease_id,finished=timezone.now(),interval=60,summary={}))
    def test_cannot_complete_unreturned_handler(self):
        row=claim('synthetic-m4',timezone.now(),'lease-1')
        with self.assertRaisesRegex(RuntimeError,'before handler returned'):
            complete_claim(row,row.lease_id,finished=timezone.now(),interval=60,summary={})
        self.assertEqual(receipt_query(row).get().status,'running')
        self.assertIsNone(OperationRun.objects.get(pk=row.pk).last_success)
    def test_expiry_takeover_does_not_certify_stale_receipt(self):
        row=claim('synthetic-m4',timezone.now(),'lease-1')
        OperationRun.objects.filter(pk=row.pk).update(lease_until=timezone.now()-timedelta(seconds=1))
        self.assertFalse(release_claim(row,row.lease_id,next_due=timezone.now()))
        newer=claim(row.task,timezone.now(),'lease-2')
        self.assertGreater(newer.lease_fencing_token,row.lease_fencing_token)
        self.assertEqual(receipt_query(row).get().status,'abandoned')
        self.assertEqual(receipt_query(newer).get().status,'running')
    def test_failure_receipt_and_retry_time(self):
        row=claim('synthetic-m4',timezone.now(),'lease-1')
        due=timezone.now()+timedelta(minutes=2)
        self.assertTrue(release_claim(row,row.lease_id,next_due=due,failures=1,last_error='ValueError',outcome='failed'))
        self.assertEqual(receipt_query(row).get().status,'failed')
        self.assertEqual(OperationRun.objects.get(pk=row.pk).next_due,due)
        self.assertIsNone(claim(row.task,timezone.now(),'lease-2'))
    def test_partial_and_abandoned_cycles_not_success(self):
        token=begin_cycle();new=begin_cycle()
        self.assertFalse(finish_cycle(token,{'test':'ok'}))
        self.assertEqual(MaintenanceRun.objects.get(task=CYCLE_HISTORY,details__token=token).status,'abandoned')
        self.assertTrue(finish_cycle(new,{'test':'failed','other':'ok'}))
        self.assertEqual(cycle_health()['state'],'cycle partial')
    def test_interruption_terminal_but_not_completed(self):
        token=begin_cycle()
        self.assertTrue(finish_cycle(token,error='WorkerStop'))
        self.assertFalse(finish_cycle(token,{'test':'ok'}))
        self.assertEqual(cycle_health()['state'],'cycle interrupted')
        self.assertIsNone(cycle_health()['finished_at'])
    def test_claim_receipt_creation_failure_rolls_back(self):
        with patch('cwic.worker_receipts_r111.start_receipt',side_effect=RuntimeError('synthetic')):
            with self.assertRaises(RuntimeError):claim('synthetic-m4',timezone.now(),'lease-1')
        self.assertFalse(OperationRun.objects.filter(task='synthetic-m4').exists())
    def test_event_worker_stop_rolls_back_and_propagates(self):
        from .services import record_event
        from .event_delivery056 import claim as event_claim, process
        from .operations_intelligence056 import CONSUMER, observe
        event=record_event(key='synthetic-m4-event',kind='finance.payment_verified',payload={})
        delivery=EventDelivery056.objects.create(event=event,consumer=CONSUMER)
        item=event_claim(CONSUMER)
        def stopped(e):
            observe(e)
            raise TaskStop('synthetic')
        with self.assertRaises(TaskStop):process(item,stopped)
        delivery.refresh_from_db();self.assertEqual(delivery.status,'running')
        self.assertFalse(OperationalEventDay056.objects.exists())
    def test_observer_closes_expired_history_without_releasing_claim(self):
        from .supervision_m08 import observe
        row=claim('synthetic-m4',timezone.now(),'lease-1')
        now=timezone.now();OperationRun.objects.filter(pk=row.pk).update(lease_until=now-timedelta(seconds=1))
        receipt_query(row).update(started_at=now-timedelta(minutes=31))
        result=observe();self.assertEqual(result['observations'],1)
        self.assertEqual(receipt_query(row).get().status,'abandoned')
        self.assertEqual(OperationRun.objects.get(pk=row.pk).lease_id,'lease-1')
