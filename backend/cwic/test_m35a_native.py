"""Staged ORM tests: run with the isolated native project test settings."""
from datetime import datetime,timezone
from unittest.mock import patch
from uuid import uuid4
from django.test import TransactionTestCase
from django.db import transaction
from . import capacity_m27b as queue,inference_budget_r158 as budget,inference_gateway_r136 as gateway
from .capacity_rules_m27b import DEFAULT
from .adaptive_compute_rules_m35a import InferenceQueueError
from .resource_admission_r119 import lock

class M35AQueueNative(TransactionTestCase):
    def test_account_fifo_cancellation_and_reuse(self):
        now=datetime(2026,12,11,8,tzinfo=timezone.utc)
        a,b=str(uuid4()),str(uuid4())
        with patch('django.utils.timezone.now',return_value=now),patch.object(queue,'current',return_value=(0,dict(DEFAULT,queue_limit=8,wait_seconds=10))):
            with queue.student_ticket('paid_academic','1',a) as first:
                self.assertTrue(first.ready())
                with queue.student_ticket('paid_academic','2',b) as second:
                    self.assertFalse(second.ready())
                    with self.assertRaises(InferenceQueueError):
                        with queue.student_ticket('paid_academic','1',str(uuid4())):pass
                    self.assertEqual(queue.cancel_student_ticket('2',a),'not_pending')
                    self.assertEqual(queue.cancel_student_ticket('1',a),'cancellation_requested')
                    with self.assertRaises(InferenceQueueError):first.check()
                    self.assertTrue(second.ready());second.running();second.check()
            with queue.student_ticket('paid_academic','1',str(uuid4())) as again:self.assertTrue(again.ready())
    def test_transport_hold_and_no_uncertain_refund(self):
        now=datetime(2026,12,11,8,tzinfo=timezone.utc);day=int(now.timestamp())//86400
        with patch('django.utils.timezone.now',return_value=now):
            with transaction.atomic(durable=True):
                master,rows,_=budget._global_state_locked()
                budget._write_global_locked(86400,'paid_academic',master,rows,day,10)
                slot=lock(gateway.MODEL_SLOT_KEY);slot.window=int(now.timestamp())+135;slot.reserved_bytes=42
                slot.inference_meta=dict(day=day,lane='paid_academic',held=10,evidence=None,inflight=False,attempts=0,completed=0,settled=False)
                slot.save(update_fields=['window','reserved_bytes','inference_meta'])
            hold=dict(token=42,held=10,evidence=None)
            stage=budget.begin_student_transport(hold,{},86400)
            self.assertEqual(stage,1);self.assertEqual(budget.settle_student_hold(hold,{},1),0)
            budget.complete_student_transport(hold,stage)
            self.assertEqual(budget.settle_student_hold(hold,{},1),0)
            self.assertEqual(budget.settle_student_hold(hold,{},1),0)
            with transaction.atomic(durable=True):self.assertEqual(lock(budget.GLOBAL_KEY).reserved_bytes,120)

    def test_simultaneous_fixed_transport_single_winner(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import close_old_connections, OperationalError
        now=datetime(2026,12,11,8,tzinfo=timezone.utc)
        with patch('django.utils.timezone.now',return_value=now):
            token=gateway._acquire_model_slot();barrier=Barrier(2)
            def contender():
                close_old_connections()
                try:
                    barrier.wait(timeout=5)
                    try:return budget.begin_fixed_transport(token)
                    except (ValueError,OperationalError):return None
                finally:close_old_connections()
            with ThreadPoolExecutor(max_workers=2) as pool:
                results=list(pool.map(lambda _:contender(),range(2)))
            self.assertEqual(results.count(1),1)
            self.assertEqual(results.count(None),1)
            budget.complete_student_transport({'token':token},1)
            gateway._release_model_slot(token)

    def test_expired_unknown_fixed_transport_recovery(self):
        from datetime import timedelta
        now=datetime(2026,12,11,8,tzinfo=timezone.utc)
        with patch('django.utils.timezone.now',return_value=now):
            token=gateway._acquire_model_slot();stage=budget.begin_fixed_transport(token)
            gateway._release_model_slot(token)
        with patch('django.utils.timezone.now',return_value=now+timedelta(seconds=136)),patch.object(gateway,'_confirmed_stale_stop',return_value=False):
            with self.assertRaises(gateway.AdmissionDenied):gateway._acquire_model_slot()
            budget.complete_student_transport({'token':token},stage)
            replacement=gateway._acquire_model_slot();self.assertNotEqual(token,replacement)
            gateway._release_model_slot(token);gateway._check_model_slot(replacement)
            gateway._release_model_slot(replacement)

    def test_adaptive_headroom_atomic_and_uncertain_charge(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import close_old_connections, OperationalError
        now=datetime(2026,12,11,8,tzinfo=timezone.utc)
        with patch('django.utils.timezone.now',return_value=now):
            token=gateway._acquire_model_slot()
            with transaction.atomic(durable=True):
                master,rows,day=budget._global_state_locked()
                hold=budget._open_student_hold_locked(master,rows,lock(gateway.MODEL_SLOT_KEY),day,240,'paid_academic',token,10,'d'*64)
            barrier=Barrier(2)
            def contender(required):
                close_old_connections()
                try:
                    barrier.wait(timeout=5)
                    try:return budget.advance_student_hold(hold,required)
                    except OperationalError:return None
                finally:close_old_connections()
            with ThreadPoolExecutor(max_workers=2) as pool:
                result=list(pool.map(contender,[25,45]))
            self.assertTrue(any(x is not None for x in result))
            with transaction.atomic(durable=True):
                master,rows,day=budget._global_state_locked()
                self.assertEqual(budget._effective_usage(master,rows,day)[1],120)
                self.assertEqual(master.reserved_bytes+master.inference_meta['remaining'],120)
            stage=budget.begin_student_transport(hold,{},240)
            with patch.object(budget,'_protected_adaptive_record',return_value=(None,None,None)):
                self.assertEqual(budget.settle_student_hold(hold,{},5),0)
            gateway._release_model_slot(token)
            with self.assertRaises(gateway.AdmissionDenied):gateway._acquire_model_slot()
            budget.complete_student_transport(hold,stage)
            gateway._release_model_slot(token)
            with transaction.atomic(durable=True):
                self.assertEqual(lock(budget.GLOBAL_KEY).reserved_bytes,120)
                self.assertEqual(lock(budget.GLOBAL_KEY).inference_meta,{})

    def test_adaptive_stale_rollover_recovery(self):
        from datetime import timedelta
        now=datetime(2026,12,11,23,55,tzinfo=timezone.utc)
        with patch('django.utils.timezone.now',return_value=now):
            token=gateway._acquire_model_slot()
            with transaction.atomic(durable=True):
                master,rows,day=budget._global_state_locked()
                hold=budget._open_student_hold_locked(master,rows,lock(gateway.MODEL_SLOT_KEY),day,240,'paid_academic',token,10,'d'*64)
            stage=budget.begin_student_transport(hold,{},240)
        with patch('django.utils.timezone.now',return_value=now+timedelta(minutes=6)),patch.object(gateway,'_confirmed_stale_stop',return_value=False):
            with self.assertRaises(gateway.AdmissionDenied):gateway._acquire_model_slot()
            with self.assertRaises(ValueError):budget.reserve_global(240)
            budget.complete_student_transport(hold,stage)
            replacement=gateway._acquire_model_slot()
            self.assertNotEqual(token,replacement)
            with transaction.atomic(durable=True):
                master=lock(budget.GLOBAL_KEY)
                self.assertEqual(master.window,day);self.assertEqual(master.reserved_bytes,120)
                self.assertEqual(master.inference_meta,{})
            gateway._release_model_slot(replacement)

    def test_contained_reservation_concurrent_extensions(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from types import SimpleNamespace
        from django.db import close_old_connections, OperationalError
        now=datetime(2026,12,11,8,tzinfo=timezone.utc)
        with patch('django.utils.timezone.now',return_value=now):
            token=gateway._acquire_model_slot()
            runtime=SimpleNamespace(matches=lambda evidence,profile:True,identity='e'*64)
            with transaction.atomic(durable=True):
                master,rows,day=budget._global_state_locked()
                hold=budget._open_student_hold_locked(master,rows,lock(gateway.MODEL_SLOT_KEY),day,20,'paid_academic',token,10,'d'*64,runtime=runtime)
            self.assertTrue(hold['bounded']);barrier=Barrier(2)
            def contender(required):
                close_old_connections()
                try:
                    barrier.wait(timeout=5)
                    try:return budget.extend_bounded_hold(hold,required,20)
                    except OperationalError:return None
                finally:close_old_connections()
            with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(contender,[15,20]))
            self.assertTrue(any(x is not None for x in results))
            self.assertEqual(budget.extend_bounded_hold(hold,20,20),20)
            with self.assertRaises(budget.QuotaDenied):budget.extend_bounded_hold(hold,21,20)
            with transaction.atomic(durable=True):self.assertEqual(lock(budget.GLOBAL_KEY).reserved_bytes,20)
            budget.complete_bounded_runtime(hold,'unstarted')
            with patch.object(budget,'_protected_adaptive_record',return_value=(None,None,None)):
                self.assertEqual(budget.settle_student_hold(hold,{},1),0)
                self.assertEqual(budget.settle_student_hold(hold,{},1),0)
            gateway._release_model_slot(token)
            with transaction.atomic(durable=True):self.assertEqual(lock(budget.GLOBAL_KEY).reserved_bytes,120)
