"""M35A focused runtime/ledger tests. Fake control files are not kernel proof."""
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch, Mock

from cwic import inference_budget_r158 as budget,inference_gateway_r136 as gateway
from cwic import runtime_boundary_m35a as boundary
from cwic.capacity_rules_m27b import reserve_lanes
from test_m35a_queue import POLICY, RECORD, NOW
import test_m24b_r158 as fixtures

POLICY={**POLICY,'runtime_sha256':'f'*64}
CAL='d'*64
RUNTIME='e'*64
REVIEW=dict(schema=1,owner_reviewed=True,m47b_reviewed=True,m47c_reviewed=True,
            exclusive_tree_reviewed=True,no_escape_reviewed=True,restart_fenced_reviewed=True,
            host_identity='host',boot_id='boot',cgroup_inode=50,daemon_pid=51,daemon_start_ticks=52,
            runtime_sha256='f'*64,runtime_version=POLICY['runtime_version'],model_digest=POLICY['digest'],
            acceptance_sha256=POLICY['evidence_sha256'],calibration_sha256=CAL,release_commit=POLICY['release_commit'],
            expires_at=RECORD['expires_at'],stop_margin_seconds=1)

class RuntimeReview(unittest.TestCase):
    def test_exact_owner_review_only(self):
        self.assertTrue(boundary.review_valid(REVIEW,POLICY,CAL,'host','boot',NOW))
        for changes in ({'runtime_sha256':'0'*64},{'daemon_pid':1},{'daemon_start_ticks':True},{'boot_id':'stale'},{'cgroup_inode':False},
                        {'calibration_sha256':'x'*64},{'stop_margin_seconds':0},{'stop_margin_seconds':11},
                        {'no_escape_reviewed':False},{'restart_fenced_reviewed':False},{'m47b_reviewed':False},
                        {'expires_at':'2025-01-01T00:00:00Z'},{'cgroup':'/'}):
            with self.subTest(changes=changes):self.assertFalse(boundary.review_valid({**REVIEW,**changes},POLICY,CAL,'host','boot',NOW))
        self.assertIsNone(boundary.approved_runtime({}))
        with patch.object(boundary.sys,'platform','win32'):self.assertIsNone(boundary.approved_runtime(POLICY))
    def test_peer_validation_fails_closed(self):
        runtime=boundary.RuntimeBoundary(REVIEW,RUNTIME,None,None)
        sock=Mock();sock.getsockname.return_value=('127.0.0.1',49152);sock.getpeername.return_value=('127.0.0.1',9999)
        with patch.object(boundary,'_verify_daemon'):
            with self.assertRaises(boundary.BoundaryError):runtime.verify_peer(sock)
        self.assertTrue(runtime.matches(CAL,10));self.assertFalse(runtime.matches(CAL,120));self.assertFalse(runtime.matches('bad',10))
    def test_no_privileged_or_arbitrary_group(self):
        self.assertEqual(boundary.CGROUP,'/system.slice/campuswalk-ollama.service')
        with patch.object(boundary.os,'geteuid',return_value=0):
            with self.assertRaises(boundary.BoundaryError):boundary._open_kernel_group(REVIEW)

@unittest.skipUnless(sys.platform=='linux' and hasattr(socket,'SOCK_SEQPACKET'),'Linux transient guard protocol test')
class GuardProcess(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.kill=root/'kill';self.events=root/'events';self.kill.write_bytes(b'');self.events.write_bytes(b'populated 1\n')
        self.runtime=boundary.RuntimeBoundary(REVIEW,RUNTIME,os.open(self.kill,os.O_WRONLY),os.open(self.events,os.O_RDONLY));self.addCleanup(self.runtime.close)
    def guard(self,held=7):
        g=self.runtime.arm(time.monotonic(),held)
        self.addCleanup(lambda: g.finish(False) if g.result is None and not g.sock._closed else None)
        return g
    def observe_fake_kernel(self):
        # This test double stands in for cgroup.events. Only the real kernel
        # test may claim process-tree termination.
        observed=threading.Event()
        def watch():
            end=time.monotonic()+12
            while time.monotonic()<end:
                if self.kill.read_bytes():
                    self.events.write_bytes(b'populated 0\n');observed.set();return
                time.sleep(.01)
        t=threading.Thread(target=watch);t.start();self.addCleanup(t.join,12)
        return observed
    def test_clean_disarm_keeps_warm_runtime(self):
        g=self.guard();self.assertEqual(g.finish(True),'finished');self.assertEqual(self.kill.read_bytes(),b'');self.assertTrue(boundary.populated(self.runtime.events))
        self.assertEqual(g.finish(False),'finished')
    def test_extension_prevents_old_deadline_kill(self):
        g=self.guard(6);g.extend(12);time.sleep(max(0,g.started+5.05-time.monotonic()));g.check()
        self.assertEqual(g.finish(True),'finished');self.assertEqual(self.kill.read_bytes(),b'')
    def test_independent_deadline_without_parent_polling(self):
        observed=self.observe_fake_kernel();g=self.guard(6)
        self.assertTrue(observed.wait(10));self.assertEqual(g.finish(True),'stopped')
        self.assertEqual(self.kill.read_bytes(),b'1')
        with self.assertRaises(boundary.BoundaryError):g.check()
    def test_parent_eof_triggers_stop(self):
        observed=self.observe_fake_kernel();g=self.guard(7);g.sock.close()
        self.assertTrue(observed.wait(3));self.assertEqual(g.child.wait(timeout=3),0)
        self.assertFalse(boundary.populated(self.runtime.events));g.result='stopped'
    def test_uncertain_stop_not_a_terminal_receipt(self):
        g=self.guard();self.assertEqual(g.finish(False),'uncertain');self.assertTrue(boundary.populated(self.runtime.events))
    def test_guard_crash_parent_still_stops_tree(self):
        observed=self.observe_fake_kernel();g=self.guard();g.child.kill();g.child.wait(timeout=2)
        with self.assertRaises(boundary.BoundaryError):g.check()
        self.assertEqual(g.finish(False),'stopped');self.assertTrue(observed.is_set())
    def test_unfunded_or_stale_extension_rejected(self):
        g=self.guard()
        with self.assertRaises(boundary.BoundaryError):g.extend(121)
        with self.assertRaises(boundary.BoundaryError):g.extend(2)
        self.assertEqual(g.finish(True),'finished')

class BoundedLedger(unittest.TestCase):
    setUp=fixtures.Budget.setUp
    check_quiet=fixtures.Budget.check_quiet
    check_model_slot=fixtures.Budget.check_model_slot
    fake_student_reservation=fixtures.Budget.fake_student_reservation
    def open(self,profile=10,lane='paid_academic',safe=1200):
        from django.db import transaction
        from cwic.resource_admission_r119 import lock
        token=gateway._acquire_model_slot();runtime=boundary.RuntimeBoundary(REVIEW,RUNTIME,None,None)
        with transaction.atomic(durable=True):
            master,rows,day=budget._global_state_locked()
            return budget._open_student_hold_locked(master,rows,lock(gateway.MODEL_SLOT_KEY),day,safe,lane,token,profile,CAL,runtime=runtime)
    def accepted(self):
        from contextlib import ExitStack
        stack=ExitStack()
        stack.enter_context(patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,CAL,'host')))
        stack.enter_context(patch.object(boundary,'runtime_review_current',return_value=True))
        return stack
    def test_genuine_small_hold_near_ceiling(self):
        budget.reserve_global(130,'paid_academic') # 120 charged, only 10 available
        hold=self.open(safe=130);self.assertTrue(hold['bounded']);master=self.rows[budget.GLOBAL_KEY]
        self.assertEqual(master.reserved_bytes,130);self.assertEqual(master.inference_meta['remaining'],0)
        stage=budget.begin_student_transport(hold,POLICY,130);self.assertEqual(master.reserved_bytes,130)
        with self.assertRaises(budget.QuotaDenied):budget.extend_bounded_hold(hold,15,130)
        self.assertEqual(master.reserved_bytes,130)
        budget.complete_student_transport(hold,stage);self.assertTrue(budget.bounded_can_finish(hold))
        budget.complete_bounded_runtime(hold,'finished')
        with self.accepted():
            self.assertEqual(budget.settle_student_hold(hold,POLICY,7.1),2);self.assertEqual(budget.settle_student_hold(hold,POLICY,7.1),0)
        master=self.rows[budget.GLOBAL_KEY];self.assertEqual(master.reserved_bytes,128);self.assertEqual(master.inference_meta,{})
        gateway._release_model_slot(hold['token']);self.assertEqual(self.rows[gateway.MODEL_SLOT_KEY].reserved_bytes,0)
    def test_extension_is_atomic_and_free_cap_enforced(self):
        with self.assertRaises(budget.QuotaDenied):self.open(lane='free_promo',safe=200)
        gateway._release_model_slot(self.rows[gateway.MODEL_SLOT_KEY].reserved_bytes)
        # Paid bounded hold under 20 seconds of available headroom.
        budget.reserve_global(140,'paid_academic')
        hold=self.open(lane='paid_academic',safe=140);master=self.rows[budget.GLOBAL_KEY]
        stage=budget.begin_student_transport(hold,POLICY,140)
        self.assertEqual(budget.extend_bounded_hold(hold,20,140),20)
        self.assertEqual(budget.extend_bounded_hold(hold,20,140),20)
        with self.assertRaises(budget.QuotaDenied):budget.extend_bounded_hold(hold,21,140)
        with self.assertRaises(ValueError):budget.reserve_global(140,'paid_academic')
        self.assertEqual(master.reserved_bytes,140)
        with self.assertRaises(ValueError):budget.complete_bounded_runtime(hold,'finished')
        self.assertFalse(budget.bounded_can_finish(hold))
        budget.complete_bounded_runtime(hold,'stopped')
        with self.assertRaises(ValueError):budget.complete_student_transport(hold,stage)
        with self.accepted():self.assertEqual(budget.settle_student_hold(hold,POLICY,18.2),1)
        master=self.rows[budget.GLOBAL_KEY];self.assertEqual(master.reserved_bytes,139);self.assertEqual(master.inference_meta,{})
    def test_uncertainty_fences_and_full_charge(self):
        hold=self.open();budget.begin_student_transport(hold,POLICY,1200);budget.complete_bounded_runtime(hold,'uncertain')
        with self.accepted():
            self.assertEqual(budget.settle_student_hold(hold,POLICY,5),0);self.assertEqual(budget.settle_student_hold(hold,POLICY,5),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        gateway._release_model_slot(hold['token']);self.now+=timedelta(seconds=136)
        with patch.object(gateway,'_confirmed_stale_stop',return_value=False):
            with self.assertRaises(gateway.AdmissionDenied):gateway._acquire_model_slot()
        with patch.object(gateway,'_confirmed_stale_stop',return_value=True):replacement=gateway._acquire_model_slot()
        self.assertNotEqual(replacement,hold['token']);self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].inference_meta,{})
    def test_crash_before_post_still_requires_exact_stop_at_rollover(self):
        self.now=NOW.replace(hour=23,minute=55,second=0);hold=self.open();old_day=self.rows[budget.GLOBAL_KEY].window
        self.now+=timedelta(minutes=6)
        with self.assertRaises(ValueError):budget.reserve_global(1200)
        with patch.object(gateway,'_confirmed_stale_stop',return_value=False):
            with self.assertRaises(gateway.AdmissionDenied):gateway._acquire_model_slot()
        with patch.object(gateway,'_confirmed_stale_stop',return_value=True):replacement=gateway._acquire_model_slot()
        master=self.rows[budget.GLOBAL_KEY];self.assertEqual(master.window,old_day);self.assertEqual(master.reserved_bytes,120);self.assertEqual(master.inference_meta,{})
        self.assertNotEqual(replacement,hold['token'])
    def test_evidence_change_or_measured_overrun_never_refunds(self):
        hold=self.open();stage=budget.begin_student_transport(hold,POLICY,1200);budget.complete_student_transport(hold,stage);budget.complete_bounded_runtime(hold,'finished')
        with self.accepted():self.assertEqual(budget.settle_student_hold(hold,POLICY,12),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        gateway._release_model_slot(hold['token'])
        hold=self.open();budget.complete_bounded_runtime(hold,'unstarted')
        with patch.object(budget,'_protected_adaptive_record',return_value=(None,None,None)):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,1),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,240)
    def test_fixed_lane_no_smaller_authority(self):
        token=gateway._acquire_model_slot();budget.reserve_global(1200,'paid_academic')
        stage=budget.begin_fixed_transport(token);self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        with self.assertRaises(ValueError):budget.begin_fixed_transport(token)
        budget.complete_student_transport({'token':token},stage);gateway._release_model_slot(token)

class WorkloadAndGateway(unittest.TestCase):
    def test_synthetic_5000_mixed_funded_workflows(self):
        # Accounting simulation, not model performance. Each clean workflow
        # has a synthetic independent stop contract; no concurrent model calls.
        used={'paid_academic':0,'free_promo':0,'career_discovery':0};master=0;admitted=denied=0
        for i in range(5000):
            profile,actual=( (10,8),(20,12),(45,20),(60,45) )[i%4]
            outcome=reserve_lanes(86400,used,master,'paid_academic',profile)
            if outcome is None:denied+=1;continue
            _,master,used['paid_academic']=outcome
            self.assertLessEqual(master,86400)
            if actual>profile:raise AssertionError('Test occupancy exceeded bound')
            master-=profile-actual;used['paid_academic']-=profile-actual;admitted+=1
        self.assertEqual(admitted+denied,5000);self.assertGreater(admitted,720);self.assertGreater(denied,0);self.assertLessEqual(master,86400)
        self.assertLess(86400-master,10)
    def test_gateway_extension_funded_before_guard(self):
        order=[];guard=Mock(margin=2);guard.extend.side_effect=lambda n:order.append(('guard',n))
        grant=SimpleNamespace(compute={'held':10,'bounded':True},runtime_guard=guard,started=0,measured=(1000,'identity'))
        def commit(hold,required,safe):order.append(('ledger',required));return required
        with patch.object(gateway,'monotonic',return_value=7),patch.object(budget,'extend_bounded_hold',side_effect=commit):gateway._advance_active_hold(grant)
        self.assertEqual(order,[('ledger',15),('guard',15)]);self.assertEqual(grant.compute['held'],15)
        guard.extend.reset_mock();grant.compute['held']=10
        with patch.object(gateway,'monotonic',return_value=7),patch.object(budget,'extend_bounded_hold',side_effect=budget.QuotaDenied(1)):
            gateway._advance_active_hold(grant)
        guard.extend.assert_not_called();self.assertEqual(grant.compute['held'],10);self.assertTrue(grant.compute['extension_denied'])
    def test_peer_pinned_before_http_bytes(self):
        from cwic.academic_generation_r90 import LocalModelConnection
        import http.client,json
        from cwic.model_identity_r180 import MODEL
        from test_m18a_r136 import model_body
        conn=LocalModelConnection('127.0.0.1',11434,timeout=1);order=[]
        with patch.object(gateway,'authorize_transport',side_effect=lambda *x:x[2]),patch.object(gateway,'begin_real_transport',return_value=1),patch.object(gateway,'contained_transport_peer',side_effect=lambda c:order.append('peer')),patch.object(http.client.HTTPConnection,'request',side_effect=lambda *a,**k:order.append('post')):
            conn.request('POST','/api/generate',body=model_body(MODEL))
        self.assertEqual(order,['peer','post'])
        with patch.object(gateway,'authorize_transport',side_effect=lambda *x:x[2]),patch.object(gateway,'begin_real_transport',return_value=1),patch.object(gateway,'contained_transport_peer',side_effect=boundary.BoundaryError('identity')),patch.object(http.client.HTTPConnection,'request') as post:
            with self.assertRaises(boundary.BoundaryError):conn.request('POST','/api/generate',body=model_body(MODEL))
            post.assert_not_called()
