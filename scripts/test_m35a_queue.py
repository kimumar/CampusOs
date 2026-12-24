"""Focused synthetic policy and real ledger-function regressions, not host benchmarks."""
import unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from types import SimpleNamespace
from cwic import adaptive_compute_rules_m35a as rules
from cwic import inference_budget_r158 as budget,inference_gateway_r136 as gateway
from cwic.capacity_rules_m27b import reserve_lanes
import test_m24b_r158 as fixtures
NOW=fixtures.NOW

POLICY={'digest':'a'*64,'evidence_sha256':'b'*64,'runtime_version':'test','release_commit':'c'*40,'expires_at':'2027-01-01T00:00:00+00:00'}
RECORD={'schema':1,'owner_reviewed':True,'m47b_reviewed':True,'m47c_reviewed':True,'model_digest':POLICY['digest'],'acceptance_sha256':POLICY['evidence_sha256'],'runtime_version':'test','host_identity':'host','release_commit':POLICY['release_commit'],'expires_at':'2026-12-31T00:00:00+00:00','whole_workflow_seconds':{'simple':10,'standard':20,'advanced':45,'complex':120}}

def meta(account,order,lane='paid_academic',state='queued'):
    return dict(account=f'{account:064x}',request=f'{order:064x}',lane=lane,order=order,state=state)

class Rules(unittest.TestCase):
    def test_profiles_and_fallback(self):
        for p,n in RECORD['whole_workflow_seconds'].items():self.assertEqual(rules.initial_seconds(p,RECORD,POLICY,'host',NOW),n)
        for record in (None,{**RECORD,'m47b_reviewed':False},{**RECORD,'expires_at':'2025-01-01T00:00:00+00:00'},{**RECORD,'whole_workflow_seconds':dict(RECORD['whole_workflow_seconds'],simple=True)}):
            self.assertEqual(rules.initial_seconds('simple',record,POLICY,'host',NOW),120)
        self.assertEqual(rules.initial_seconds('simple',RECORD,POLICY,'wrong',NOW),120)
    def test_workload(self):
        self.assertEqual(rules.workload({'q':'a'},1),'simple')
        self.assertEqual(rules.workload({'q':'a'},3),'standard')
        self.assertEqual(rules.workload({'q':'a'*1000},3),'advanced')
        self.assertEqual(rules.workload({'q':'a'},1,vision=True),'complex')
    def test_roundup_and_uncertainty(self):
        for elapsed,confirmed,day,expected in [(14.01,True,1,105),(0,True,1,119),(0,False,1,0),(10,True,2,0),(float('nan'),True,1,0),(121,True,1,0)]:
            self.assertEqual(rules.settlement_delta(120,elapsed,confirmed=confirmed,day=day,current_day=1),expected)
        self.assertEqual(rules.extension_amount(10,120),110)
        with self.assertRaises(ValueError):rules.extension_amount(10,121)
    def test_queue_paid_order_and_account_bound(self):
        rows=[(0,{}) for _ in range(8)]
        rows[0]=(100,meta(1,1,'free_promo'));rows[1]=(100,meta(2,2));rows[2]=(100,meta(3,3))
        self.assertEqual(rules.queue_head(rows,10),1)
        with self.assertRaises(rules.InferenceQueueError):rules.queue_choice(rows,10,8,meta(2,2)['account'],'paid_academic')
        rows[1][1]['state']='cancelled';self.assertEqual(rules.queue_head(rows,10),2)
        rows[2][1]['state']='running';self.assertEqual(rules.queue_head(rows,10),0)
        self.assertEqual(rules.queue_choice(rows,100,8,meta(2,2)['account'],'paid_academic'),0)
    def test_invalid_live_metadata_fails_closed(self):
        with self.assertRaises(rules.InferenceQueueError):rules.queue_head([(100,{})]+[(0,{})]*7,10)
    def test_5000_demand_synthetic_bursts(self):
        admitted=denied=0;used={'paid_academic':0,'free_promo':0,'career_discovery':0};master=0
        for cycle in range(25):
            rows=[(0,{}) for _ in range(8)];order=0
            for acct in range(200):
                order+=1
                try:slot=rules.queue_choice(rows,10,8,meta(acct,order)['account'],'paid_academic')
                except rules.InferenceQueueError:denied+=1;continue
                rows[slot]=(20,meta(acct,order));admitted+=1
            self.assertEqual(sum(r[0]>10 for r in rows),8)
            for expected in range(8):
                self.assertEqual(rules.queue_head(rows,10),expected);rows[expected]=(0,{})
        self.assertEqual((admitted,denied),(200,4800))
        # Independent 24-hour accounting ceiling, not concurrent runtime throughput.
        for i in range(5000):
            result=reserve_lanes(86400,used,master,'paid_academic',120)
            if result is None:break
            _,master,used['paid_academic']=result
        self.assertEqual(i,720);self.assertEqual(master,86400)
    def test_free_residual_cannot_exceed_tenth(self):
        used={'paid_academic':0,'free_promo':0,'career_discovery':0};master=0
        for _ in range(100):
            result=reserve_lanes(1200,used,master,'free_promo',10)
            if result is None:break
            _,master,used['free_promo']=result
        self.assertLessEqual(master,120)

class Ledger(unittest.TestCase):
    # Reuse the exact existing synthetic transaction/rollback fixture, not past evidence.
    setUp=fixtures.Budget.setUp
    check_quiet=fixtures.Budget.check_quiet
    check_model_slot=fixtures.Budget.check_model_slot
    fake_student_reservation=fixtures.Budget.fake_student_reservation
    def hold(self,held=10):
        from cwic.resource_admission_r119 import lock
        day=int(self.now.timestamp())//86400;slot=lock(gateway.MODEL_SLOT_KEY);slot.window=int(self.now.timestamp())+135;slot.reserved_bytes=42
        slot.inference_meta=dict(day=day,lane='paid_academic',held=held,evidence='d'*64,inflight=False,attempts=0,completed=0,settled=False)
        master,rows,_=budget._global_state_locked();budget._write_global_locked(86400,'paid_academic',master,rows,day,held)
        return dict(token=42,held=held,evidence='d'*64)
    def test_extension_and_exact_once_settlement(self):
        hold=self.hold();stage=budget.begin_student_transport(hold,POLICY,86400)
        self.assertEqual(stage,1);self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        with self.assertRaises(ValueError):budget.begin_student_transport(hold,POLICY,86400)
        budget.complete_student_transport(hold,stage)
        with self.assertRaises(ValueError):budget.complete_student_transport(hold,stage)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,14.1),105)
            self.assertEqual(budget.settle_student_hold(hold,POLICY,14.1),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,15)
        self.assertEqual(self.rows[budget.GLOBAL_LANE_KEYS['paid_academic']].reserved_bytes,15)
    def test_unknown_termination_retains_full_hold(self):
        hold=self.hold();budget.begin_student_transport(hold,POLICY,86400)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,5),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
    def test_extension_denied_rolls_back(self):
        hold=self.hold()
        with self.assertRaises(budget.QuotaDenied):budget.begin_student_transport(hold,POLICY,100)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,10)
        self.assertFalse(self.rows[gateway.MODEL_SLOT_KEY].inference_meta['inflight'])
    def test_expired_or_replaced_lease_cannot_settle(self):
        hold=self.hold();stage=budget.begin_student_transport(hold,POLICY,86400);budget.complete_student_transport(hold,stage)
        self.rows[gateway.MODEL_SLOT_KEY].reserved_bytes=43
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,1),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
    def test_invalid_evidence_no_release(self):
        hold=self.hold();stage=budget.begin_student_transport(hold,POLICY,86400);budget.complete_student_transport(hold,stage)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'wrong','host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,1),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
    def test_utc_rollover_cannot_touch_new_window(self):
        self.now=NOW.replace(hour=23,minute=59,second=50);hold=self.hold();stage=budget.begin_student_transport(hold,POLICY,86400);budget.complete_student_transport(hold,stage)
        self.now+=timedelta(seconds=20)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,1),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)

class ResumeRules(unittest.TestCase):
    def test_server_stage_plan_classifies_actual_caps(self):
        from cwic.academic_generation_r90 import preflight_context
        from cwic.model_identity_r180 import MODEL
        policy={'model':MODEL,'release_commit':'a'*40,'context_tokens':4096,'normal_tokens':220}
        plan=preflight_context(policy,'Explain momentum','explain','',plus=False)
        self.assertTrue(rules.validate_stage_plan(plan));self.assertEqual(plan[1][2],220)
        self.assertEqual(plan[2],('moderation_out',4064,32))
        self.assertEqual(rules.classify_stages({'duration':1}),'complex')
        self.assertEqual(rules.classify_stages(plan,vision=True),'complex')
        self.assertEqual(rules.classify_stages((('moderation_in',1,1),('draft',4000,200),('moderation_out',1,1))),'complex')
    def test_reviewed_120_is_not_missing_evidence(self):
        self.assertEqual(rules.calibrated_seconds('complex',RECORD,POLICY,'host',NOW),120)
        self.assertIsNone(rules.calibrated_seconds('complex',None,POLICY,'host',NOW))
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.adaptive_profile(POLICY,None,3,vision=True,now=NOW),(120,'d'*64))

class ResumeLedger(Ledger):
    # Inherit existing actual ledger-function tests; synthetic DB transaction fixture.
    def test_all_fixed_lanes_uncertain_lease_retained_and_late_terminal_safe(self):
        token=gateway._acquire_model_slot();stage=budget.begin_fixed_transport(token)
        self.assertEqual(stage,1)
        with self.assertRaises(ValueError):budget.begin_fixed_transport(token)
        gateway._release_model_slot(token)
        self.now+=timedelta(seconds=136)
        with patch.object(gateway,'_confirmed_stale_stop',return_value=False):
            with self.assertRaises(gateway.AdmissionDenied):gateway._acquire_model_slot()
        budget.complete_student_transport({'token':token},stage)
        with self.assertRaises(ValueError):budget.complete_student_transport({'token':token},stage)
        new=gateway._acquire_model_slot();self.assertNotEqual(token,new)
        gateway._release_model_slot(token);self.assertEqual(self.rows[gateway.MODEL_SLOT_KEY].reserved_bytes,new)
        gateway._release_model_slot(new)
    def test_owner_stop_proof_does_not_refund_and_old_receipt_fenced(self):
        hold=self.hold();stage=budget.begin_student_transport(hold,POLICY,86400)
        self.now+=timedelta(seconds=136)
        with patch.object(gateway,'_confirmed_stale_stop',return_value=True):new=gateway._acquire_model_slot()
        with self.assertRaises(ValueError):budget.complete_student_transport(hold,stage)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        self.assertEqual(self.rows[gateway.MODEL_SLOT_KEY].reserved_bytes,new)
    def test_fixed_rollover_denied(self):
        self.now=NOW.replace(hour=23,minute=59,second=30)
        with self.assertRaises(gateway.AdmissionDenied):gateway._acquire_model_slot()
    def test_confirmed_complex_calibration_can_reconcile_without_quota_refund(self):
        hold=self.hold(120);stage=budget.begin_student_transport(hold,POLICY,86400)
        budget.complete_student_transport(hold,stage)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,26.5),93)
            self.assertEqual(budget.settle_student_hold(hold,POLICY,26.5),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,27)

class EscrowWorkload(unittest.TestCase):
    def test_mixed_5000_workflows_serial_escrow(self):
        # Synthetic accounting only: exact terminal occupancy inputs, not timings
        # from hardware. Full one-sequence safety escrow is temporary after proof.
        used={'paid_academic':0,'free_promo':0,'career_discovery':0};master=0
        admitted=denied=0;consumed=0
        for i in range(5000):
            elapsed=(8,12,20,45)[i%4]
            outcome=reserve_lanes(86400,used,master,'paid_academic',120)
            if outcome is None:denied+=1;continue
            _,master,used['paid_academic']=outcome
            self.assertLessEqual(master,86400)
            delta=rules.settlement_delta(120,elapsed,confirmed=True,day=1,current_day=1)
            master-=delta;used['paid_academic']-=delta
            admitted+=1;consumed+=elapsed
            self.assertEqual(master,consumed)
        self.assertEqual(admitted+denied,5000)
        self.assertGreater(admitted,720);self.assertGreater(denied,0)
        self.assertLessEqual(master,86400)
        self.assertLess(86400-master,120)
    def test_stage_plan_cannot_expand_preflight(self):
        from test_m18a_r136 import synthetic_reservations,model_body
        from cwic.model_admission_r96 import _fenced
        from cwic.model_identity_r180 import MODEL
        import json,uuid
        plan=(('moderation_in',200,32),('draft',500,100),('moderation_out',4064,32))
        with synthetic_reservations() as policy,_fenced(lambda:None) as fence:
            kwargs=dict(fence=fence,authorize=lambda:True,maximum=3,policy=policy,account='a',request_id=str(uuid.uuid4()),request_payload={'q':'test'})
            with self.assertRaises(gateway.AdmissionDenied):
                with gateway.scope('paid_academic',MODEL,stage_plan={'duration':1},**kwargs):pass
            with gateway.scope('paid_academic',MODEL,stage_plan=plan,**kwargs):
                bad=json.loads(model_body());bad['prompt']='x'*250
                with self.assertRaises(gateway.AdmissionDenied):gateway.authorize_transport('POST','/api/generate',json.dumps(bad))
                gateway.authorize_transport('POST','/api/generate',model_body())
                bad=json.loads(model_body());bad['options']['num_predict']=101
                with self.assertRaises(gateway.AdmissionDenied):gateway.authorize_transport('POST','/api/generate',json.dumps(bad))
                gateway.authorize_transport('POST','/api/generate',model_body())
                gateway.authorize_transport('POST','/api/generate',model_body())
                with self.assertRaises(gateway.AdmissionDenied):gateway.authorize_transport('POST','/api/generate',model_body())

class ContingentLedger(unittest.TestCase):
    setUp=fixtures.Budget.setUp
    check_quiet=fixtures.Budget.check_quiet
    check_model_slot=fixtures.Budget.check_model_slot
    fake_student_reservation=fixtures.Budget.fake_student_reservation

    def open(self,profile=10,evidence='d'*64,lane='paid_academic',safe=86400):
        from django.db import transaction
        from cwic.resource_admission_r119 import lock
        token=gateway._acquire_model_slot()
        with transaction.atomic(durable=True):
            master,rows,day=budget._global_state_locked();slot=lock(gateway.MODEL_SLOT_KEY)
            return budget._open_student_hold_locked(master,rows,slot,day,safe,lane,token,profile,evidence)

    def effective(self):
        master,rows,day=budget._global_state_locked()
        return budget._effective_usage(master,rows,day)

    def test_book_estimate_and_convert_only_as_needed(self):
        hold=self.open();master=self.rows[budget.GLOBAL_KEY]
        self.assertTrue(hold['adaptive']);self.assertEqual(master.reserved_bytes,10)
        self.assertEqual(master.inference_meta['remaining'],110)
        stage=budget.begin_student_transport(hold,POLICY,86400)
        self.assertEqual(master.reserved_bytes,10)
        self.assertEqual(budget.advance_student_hold(hold,18),18)
        self.assertEqual(master.reserved_bytes,18);self.assertEqual(self.effective()[1],120)
        budget.complete_student_transport(hold,stage)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,14.1),105)
            self.assertEqual(budget.settle_student_hold(hold,POLICY,14.1),0)
        self.assertEqual(master.reserved_bytes,15);self.assertEqual(master.inference_meta,{})
        gateway._release_model_slot(hold['token'])
        self.assertEqual(self.rows[gateway.MODEL_SLOT_KEY].reserved_bytes,0)

    def test_headroom_unavailable_to_other_writers_including_free(self):
        # Current OWNER1 denies all Free holds; retain the contingent headroom test on paid work.
        with self.assertRaises(budget.QuotaDenied):self.open(profile=10,lane='free_promo',safe=1200)
        self.assertEqual(self.effective()[0]['free_promo'],0)
        gateway._release_model_slot(self.rows[gateway.MODEL_SLOT_KEY].reserved_bytes)
        hold=self.open(profile=10,lane='paid_academic',safe=1200)
        self.assertEqual(self.effective()[0]['paid_academic'],120)
        with self.assertRaises(budget.QuotaDenied):budget.reserve_global(1200,'free_promo')
        # Even other paid writers must see contingent master headroom.
        with self.assertRaises(budget.QuotaDenied):budget.reserve_global(200,'paid_academic')
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,10)
        self.assertEqual(budget.advance_student_hold(hold,30),30)
        self.assertEqual(self.effective()[1],120)

    def test_no_calibration_full_fallback(self):
        hold=self.open(profile=10,evidence=None)
        self.assertFalse(hold['adaptive']);self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].inference_meta,{})

    def test_uncertain_charges_full_and_late_terminal_is_not_refund(self):
        hold=self.open();stage=budget.begin_student_transport(hold,POLICY,86400)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,3),0)
            self.assertEqual(budget.settle_student_hold(hold,POLICY,3),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        gateway._release_model_slot(hold['token']);self.assertEqual(self.rows[gateway.MODEL_SLOT_KEY].reserved_bytes,hold['token'])
        budget.complete_student_transport(hold,stage)
        with self.assertRaises(ValueError):budget.complete_student_transport(hold,stage)
        gateway._release_model_slot(hold['token']);self.assertEqual(self.rows[gateway.MODEL_SLOT_KEY].reserved_bytes,0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)

    def test_crash_retains_headroom_until_verified_stop(self):
        hold=self.open();stage=budget.begin_student_transport(hold,POLICY,86400)
        self.now+=timedelta(seconds=136)
        with patch.object(gateway,'_confirmed_stale_stop',return_value=False):
            with self.assertRaises(gateway.AdmissionDenied):gateway._acquire_model_slot()
        self.assertEqual(self.effective()[1],120)
        with patch.object(gateway,'_confirmed_stale_stop',return_value=True):new=gateway._acquire_model_slot()
        self.assertNotEqual(new,hold['token']);self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].inference_meta,{})
        with self.assertRaises(ValueError):budget.complete_student_transport(hold,stage)

    def test_cross_day_crash_keeps_previous_charge_before_new_admission(self):
        self.now=NOW.replace(hour=23,minute=55,second=0)
        hold=self.open();budget.begin_student_transport(hold,POLICY,86400)
        old_day=self.rows[budget.GLOBAL_KEY].window
        self.now+=timedelta(minutes=6)
        with self.assertRaises(ValueError):budget.reserve_global(86400)
        with patch.object(gateway,'_confirmed_stale_stop',return_value=True):new=gateway._acquire_model_slot()
        self.assertNotEqual(new,hold['token']);self.assertEqual(self.rows[budget.GLOBAL_KEY].window,old_day)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        budget.reserve_global(86400);self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        self.assertGreater(self.rows[budget.GLOBAL_KEY].window,old_day)

    def test_expired_evidence_never_releases(self):
        hold=self.open();stage=budget.begin_student_transport(hold,POLICY,86400);budget.complete_student_transport(hold,stage)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'wrong','host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,2),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)

    def test_conservative_capacity_after_owner_reduction(self):
        hold=self.open();stage=budget.begin_student_transport(hold,POLICY,86400)
        self.assertEqual(budget.advance_student_hold(hold,30),30)
        # A capacity reduction cannot erase already-protected consumption.
        with self.assertRaises(ValueError):budget.reserve_global(20)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,30),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,120)
        with self.assertRaises(ValueError):budget.reserve_global(20)

    def test_observed_overrun_is_charged_not_erased(self):
        hold=self.open();stage=budget.begin_student_transport(hold,POLICY,86400);budget.complete_student_transport(hold,stage)
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            self.assertEqual(budget.settle_student_hold(hold,POLICY,125.2),0)
        self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,126)

    def test_mixed_5000_real_ledger_simulation(self):
        # Simulate future demand, not active allowances, measured latency or hardware capacity.
        admitted=denied=consumed=0
        with patch.object(budget,'_protected_adaptive_record',return_value=(RECORD,'d'*64,'host')):
            for i in range(5000):
                profile,elapsed=((10,8),(20,12),(45,20),(120,45))[i%4]
                if 86400-consumed<120:denied+=1;continue
                hold=self.open(profile=profile);stage=budget.begin_student_transport(hold,POLICY,86400)
                self.assertEqual(self.effective()[1],consumed+120)
                budget.complete_student_transport(hold,stage)
                self.assertEqual(budget.settle_student_hold(hold,POLICY,elapsed),120-elapsed)
                consumed+=elapsed;admitted+=1
                self.assertEqual(self.rows[budget.GLOBAL_KEY].reserved_bytes,consumed)
                gateway._release_model_slot(hold['token'])
        self.assertEqual(admitted+denied,5000);self.assertGreater(admitted,720);self.assertGreater(denied,0)
        self.assertLessEqual(consumed,86400)

class SeamlessRules(unittest.TestCase):
    def test_user_status_omits_internal_adaptive_budget(self):
        for code in ('inference_busy','inference_cancelled_or_expired','inference_already_pending'):
            err=rules.InferenceQueueError('Internal 120-second adaptive headroom',code)
            self.assertNotIn('120',err.public_detail);self.assertNotIn('headroom',err.public_detail)
            self.assertEqual(err.code,code)

    def test_length_terminal_is_private_and_not_a_complete_answer(self):
        from test_m34c_r217 import Reader,frame
        from cwic.bounded_read_r97 import bounded_model_stream
        from cwic.academic_generation_r90 import model_draft
        from cwic.model_identity_r180 import MODEL
        raw=frame('partial')+frame(done=True,done_reason='length')
        result=bounded_model_stream(Reader(raw),MODEL,32768,lambda:None,allow_incomplete_terminal=True)
        self.assertEqual(result['done_reason'],'length')
        class Stream:
            supports_academic_stream=True
            def request(self,*a,**kw):pass
            def getresponse(self):return Reader(raw)
        with patch('cwic.academic_generation_r90.confirm_model_terminal') as terminal:
            with self.assertRaisesRegex(ValueError,'Incomplete response'):model_draft(Stream(),{'model':MODEL,'options':{}},lambda:None,deadline_seconds=10)
            terminal.assert_called_once()

    def test_active_gateway_extends_automatically_without_changing_quality_budget(self):
        hold={'token':42,'held':10,'adaptive':True}
        grant=SimpleNamespace(compute=hold,started=100)
        with patch.object(gateway,'monotonic',return_value=111.2),patch.object(budget,'advance_student_hold',return_value=16) as extend:
            gateway._advance_active_hold(grant)
            extend.assert_called_once_with(hold,16)
        self.assertEqual(hold['held'],16)
        with patch.object(gateway,'monotonic',return_value=115),patch.object(budget,'advance_student_hold') as extend:
            gateway._advance_active_hold(grant);extend.assert_not_called()
        with patch.object(gateway,'monotonic',return_value=221),self.assertRaises(gateway.AdmissionDenied):gateway._advance_active_hold(grant)
