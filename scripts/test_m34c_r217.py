"""M34C focused portable protocol/authority and target workload tests."""
import io,json,threading,unittest
from pathlib import Path
from unittest.mock import patch
from cwic.bounded_read_r97 import bounded_model_stream,MODEL_STREAM_FRAME_CAP
from cwic.academic_generation_r90 import model_draft,generate
from cwic.inference_gateway_r136 import AdmissionDenied,authorize_transport,streaming_transport,PROMPT_BATCH
from cwic.model_identity_r180 import MODEL
from cwic.capacity_rules_m27b import DEFAULT,queue_slot,reserve_lanes
from cwic.career_ai_rules_r139 import RESERVE_SECONDS
from scripts.test_m18a_r136 import admitted,model_body
from scripts.test_m16_r131 import verdict_response, response, Moderator
ROOT=Path(__file__).resolve().parents[1]

def frame(text='',done=False,**extra):
    return (json.dumps(dict(model=MODEL,response=text,done=done,**extra),ensure_ascii=False)+'\n').encode()

class Reader:
    status=200
    def __init__(self,data,step=7,header=None):self.buf=io.BytesIO(data);self.step=step;self.header=header;self.closed=False;self.calls=0
    def read1(self,n):self.calls+=1;return self.buf.read(min(n,self.step))
    def getheader(self,n):return self.header
    def close(self):self.closed=True

class Protocol(unittest.TestCase):
    def read(self,raw,**kwargs):return bounded_model_stream(Reader(raw),MODEL,kwargs.pop('cap',32768),kwargs.pop('check',lambda:None),**kwargs)
    def test_split_utf8_and_complete_stop(self):
        self.assertEqual(self.read(frame('力')+frame(' and mass')+frame(done=True,done_reason='stop'))['response'],'力 and mass')
    def test_reject_incomplete_and_malformed(self):
        for raw in (frame('partial'),frame(done=True,done_reason='length'),frame(done=True,done_reason='stop')+frame('extra'),frame(done=True,done_reason='stop').rstrip(b'\n'),b'\xff\n',b'{}\n',frame('x',thinking='hidden'),frame('x',error='bad'),b'{"model":"x","model":"x"}\n',frame('x',done_reason='stop')):
            with self.subTest(raw=raw[:100]),self.assertRaises(ValueError):self.read(raw)
    def test_frame_output_count_and_wire_caps(self):
        for raw,cap in [(frame('x'*MODEL_STREAM_FRAME_CAP),32768),(frame('abc')+frame(done=True,done_reason='stop'),2),(frame('')*513+frame(done=True,done_reason='stop'),32768),(frame('x'*7000)*40,32768)]:
            with self.assertRaises(ValueError):self.read(raw,cap=cap)
        with self.assertRaises(ValueError):bounded_model_stream(Reader(b'',header='262145'),MODEL,32768,lambda:None)
    def test_deadline_and_revocation_during_read(self):
        t=[0];r=Reader(frame('a')*100+frame(done=True,done_reason='stop'))
        def clock():t[0]+=.05;return t[0]
        checks=[]
        def check():
            checks.append(1)
            if len(checks)>1:raise PermissionError('revoked')
        with self.assertRaises(PermissionError):bounded_model_stream(r,MODEL,32768,check,clock=clock)
        self.assertLess(r.calls,100)
        with self.assertRaises(TimeoutError):self.read(frame('a')*100,deadline_seconds=.1,clock=clock)
    def test_terminal_context_discard_and_numeric_counters(self):
        result=self.read(frame('safe')+frame(done=True,done_reason='stop',context=[12345]*4096,prompt_eval_count=4096,eval_count=10,eval_duration=12345))
        self.assertEqual(result['response'],'safe');self.assertNotIn('context',result);self.assertEqual(result['eval_count'],10)
        with self.assertRaises(ValueError):self.read(frame(done=True,done_reason='stop',eval_count=True))
    def test_streamed_grounded_draft_only_returns_after_post_moderation(self):
        ref='Momentum is conserved when the net external force is zero.'
        item=json.dumps({'answer':'Momentum','evidence':ref,'practice_question':''})
        sent=[];responses=[Reader(json.dumps(verdict_response('safe')).encode()),Reader(frame(item[:10])+frame(item[10:])+frame(done=True,done_reason='stop')),Reader(json.dumps(verdict_response('safe')).encode())]
        class Conn:
            supports_academic_stream=True
            def __init__(self,*a,**k):pass
            def request(self,*a,**k):sent.append(json.loads(k['body']))
            def getresponse(self):
                r=responses.pop(0)
                return r
            def close(self):pass
        result=generate(MODEL,ref,'Explain momentum','explain',connection=Conn)
        self.assertEqual(result['answer'],ref);self.assertFalse(result['verified']);self.assertEqual([p['stream'] for p in sent],[False,True,False]);self.assertFalse(responses)
    def test_private_stream_closes_on_error(self):
        r=Reader(frame('partial'));sent=[]
        class Conn:
            supports_academic_stream=True
            def request(self,*args,**kwargs):sent.append(json.loads(kwargs['body']))
            def getresponse(self):return r
        with self.assertRaises(ValueError):model_draft(Conn(),json.loads(model_body()),lambda:None,deadline_seconds=2)
        self.assertTrue(r.closed);self.assertTrue(sent[0]['stream'])
    def test_stream_requires_explicit_capability_and_server_batch(self):
        body=json.loads(model_body());body['stream']=True
        with admitted('paid_academic',MODEL,fence=lambda:None,authorize=lambda:True,maximum=2):
            with self.assertRaises(AdmissionDenied):authorize_transport('POST','/api/generate',json.dumps(body))
            with streaming_transport():
                malicious={**body,'options':{**body['options'],'num_batch':2048}}
                with self.assertRaises(AdmissionDenied):authorize_transport('POST','/api/generate',json.dumps(malicious))
                got=json.loads(authorize_transport('POST','/api/generate',json.dumps(body)))
                self.assertEqual(got['options']['num_batch'],PROMPT_BATCH);self.assertTrue(got['stream'])
            with self.assertRaises(AdmissionDenied):authorize_transport('POST','/api/generate',json.dumps(body))
    def test_actual_reported_output_budget_rejected(self):
        r=Reader(frame('answer')+frame(done=True,done_reason='stop',eval_count=33))
        class Conn:
            supports_academic_stream=True
            def request(self,*a,**k):pass
            def getresponse(self):return r
        with self.assertRaises(ValueError):model_draft(Conn(),json.loads(model_body()),lambda:None,deadline_seconds=2)
        self.assertTrue(r.closed)
    def test_single_process_generation_contention_does_not_start_second_call(self):
        from cwic.academic_generation_r90 import _LOCK
        self.assertTrue(_LOCK.acquire(False))
        errors=[];calls=[]
        def attempt():
            try:generate(MODEL,'Momentum is conserved when the net external force is zero.','Explain momentum','explain',connection=lambda *a,**k:calls.append(a))
            except Exception as exc:errors.append(exc)
        try:
            threads=[threading.Thread(target=attempt) for _ in range(8)]
            for t in threads:t.start()
            for t in threads:t.join(2)
            self.assertEqual(len(errors),8);self.assertTrue(all(isinstance(e,RuntimeError) for e in errors));self.assertEqual(calls,[])
        finally:_LOCK.release()

class Workload(unittest.TestCase):
    def test_policy_targets_remain_planned_and_single_lease_capacity(self):
        p=json.loads((ROOT/'handoff/APPROVED_ALLOWANCE_STORAGE_POLICY_R216_POL1.json').read_text())
        self.assertEqual(DEFAULT['core_plus'],150);self.assertEqual(DEFAULT['plus_daily'],10);self.assertEqual(DEFAULT['plus_monthly'],200)
        self.assertEqual(DEFAULT['core_free'],30);self.assertEqual(DEFAULT['promo_daily'],0);self.assertEqual(DEFAULT['promo_monthly'],0)
        self.assertEqual(RESERVE_SECONDS,120)
        self.assertEqual(p['allowances']['approved_target'],{'free_generation_daily':1,'free_generation_monthly':3,'free_logical_daily':30,'plus_generation_daily':25,'plus_generation_monthly':500,'plus_logical_daily':300});self.assertTrue(p['allowances']['sponsored_lifetime_plus_parity'])
        # 200 Plus/sponsored/lifetime combined, 25 requested each on a peak day.
        # Exercise the actual shared lane arithmetic, not hypothetical tokens/s.
        used={'paid_academic':0,'free_promo':0,'career_discovery':0};master=0;safe=86400;accepted=0
        for _ in range(200*25):
            result=reserve_lanes(safe,used,master,'paid_academic',RESERVE_SECONDS)
            if result is None:continue
            _,master,used['paid_academic']=result;accepted+=1
        self.assertEqual(accepted,720);self.assertEqual(master,safe)
        self.assertIsNone(reserve_lanes(safe,used,master,'free_promo',RESERVE_SECONDS))
    def test_bounded_peak_queue_and_free_residual(self):
        self.assertIsNone(queue_slot([200]*4+[0]*4,100,4))
        self.assertEqual(queue_slot([200]*3+[0]*5,100,4),3)
        used={'paid_academic':0,'free_promo':0,'career_discovery':0};master=0;safe=86400
        # R286-OWNER1 removes the historical 10% Free residual.
        self.assertIsNone(reserve_lanes(safe,used,master,'free_promo',120))
        self.assertEqual(master,0);self.assertEqual(used['free_promo'],0)
        self.assertIsNotNone(reserve_lanes(safe,used,master,'paid_academic',120))
    def test_target_workload_scenario_uses_parity_and_peak_queue(self):
        from scripts.benchmark_capacity_r343 import scenario
        a=scenario(150,25,25,800,paid_daily=25,free_daily=1,safe_seconds=86400,peak=20,profile='intended_inactive')
        self.assertEqual(a['plus_equivalent_accounts'],200);self.assertEqual(a['plus_logical_daily_ceiling'],100000)
        self.assertEqual(a['paid_monthly_30_day_upper_bound'],20000);self.assertEqual(a['paid_daily_reserved_upper_bound'],720)
        self.assertEqual(a['peak_waiting_upper_bound'],4);self.assertEqual(a['peak_rejected_lower_bound'],15);self.assertFalse(a['activation'])
        b=scenario(5,2,1,200,paid_daily=2,free_daily=1,safe_seconds=12000,peak=2)
        self.assertEqual(b['paid_daily_reserved_upper_bound'],16);self.assertEqual(b['free_daily_reserved'],0)
    def test_managed_daemon_bounds_and_device_cancel_wiring(self):
        daemon=(ROOT/'scripts/managed_ai_daemon_r130.py').read_text()
        for key in ['OLLAMA_NUM_PARALLEL','OLLAMA_MAX_LOADED_MODELS','OLLAMA_MAX_QUEUE']:self.assertIn("'"+key+"':'1'",daemon)
        dart=(ROOT/'mobile/lib/screens/campus_ai_r161.dart').read_text();api=(ROOT/'mobile/lib/services/auth_api.dart').read_text()
        self.assertIn('pending.cancel()',dart);self.assertIn('cancelCampusAiInferenceR218',dart);self.assertIn('cancellation?.attach(client)',api);self.assertIn('cancellation?.check();return result;',api)
        js=(ROOT/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();self.assertIn('epoch++;const n=epoch,id=pendingRequestId;controller.abort()',js);self.assertIn("action:'cancel_inference'",js)

if __name__=='__main__':unittest.main()
