import unittest, json, tempfile, threading, sys, uuid
from types import ModuleType, SimpleNamespace
from pathlib import Path
from unittest.mock import patch
from cwic.assistant_contract_r136 import Authority, ContractDenied, validate_tool, issue_confirmation, confirm, deterministic
from cwic.inference_gateway_r136 import scope, AdmissionDenied, staging_benchmark_principal
from cwic.academic_generation_r90 import LocalModelConnection
from cwic.model_identity_r180 import MODEL
from cwic.worker_lock_m07 import file_cycle_lock
from cwic.model_admission_r96 import _fenced, admission
from contextlib import contextmanager,ExitStack

@contextmanager
def synthetic_reservations(model=MODEL):
    policy={'model':model,'per_minute':3,'per_day':10}
    with ExitStack() as stack:
        from cwic.capacity_rules_m27b import DEFAULT
        for path,value in [('cwic.capacity_m27b.current',(0,DEFAULT)),('cwic.model_policy_r99.configured_policy',policy),('cwic.inference_budget_r158.capacity',(7200,'reviewed')),('cwic.inference_budget_r158.reserve_student_inference',None),('cwic.inference_budget_r158.reserve_global',None),('cwic.inference_budget_r158.begin_fixed_transport',1),('cwic.inference_gateway_r136._acquire_model_slot','portable-test-slot'),('cwic.inference_gateway_r136._check_model_slot',None),('cwic.inference_gateway_r136._release_model_slot',None),('cwic.inference_gateway_r136._free_promo_enabled',False),('cwic.inference_gateway_r136._free_promo_spare_capacity_check',None),('cwic.career_ai_r139.paid_demand',None)]:
            stack.enter_context(patch(path,return_value=value))
        # Only synthetic reservations bypass activation; all network calls are mocked.
        stack.enter_context(patch('accounts.ai_transition_rules_r177.require_transport',return_value=None))
        stack.enter_context(patch.dict('os.environ',{'CW_ACADEMIC_LOCAL_AI_R90':'0'}))
        yield policy

def model_body(model=MODEL):
    return json.dumps({'model':model,'stream':False,'think':False,'system':'synthetic test','prompt':'test','format':'json','keep_alive':'1m','options':{'num_ctx':4096,'num_predict':32,'temperature':0}})

@contextmanager
def admitted(lane,model,*,fence,authorize,maximum):
    with synthetic_reservations(model) as policy, _fenced(fence) as real_fence:
        if lane=='staging_benchmark':
            with staging_benchmark_principal():
                with scope(lane,model,fence=real_fence,authorize=authorize,maximum=maximum,policy=policy,account='a',request_id=str(uuid.uuid4()),request_payload={'q':'test'}):yield
        else:
            with scope(lane,model,fence=real_fence,authorize=authorize,maximum=maximum,policy=policy,account='a',request_id=str(uuid.uuid4()),request_payload={'q':'test'}):yield
ROOT=Path(__file__).resolve().parents[1]
class Contracts(unittest.TestCase):
    def setUp(self):
        self.a=Authority('a','r1',frozenset({'guidance','study'})); self.key=b'x'*32
    def test_allowlist_and_types(self):
        for name,args in [('unknown',{}),('study.plan.preview',{'minutes':True}),('study.plan.preview',{'minutes':241}),('study.plan.preview',{'minutes':1,'account':'b'}),('career.gigs.read',{'query':'all'}),('career.opportunities.read',{'query':'all'})]:
            with self.subTest(name=name,args=args),self.assertRaises(ContractDenied):validate_tool(name,args,self.a,self.a)
        self.assertEqual(validate_tool('study.plan.preview',{'minutes':30},self.a,self.a).feature,'study')
    def test_cross_account_stale_revision_and_revocation(self):
        for current in (Authority('b','r1',self.a.features),Authority('a','r2',self.a.features),Authority('a','r1',frozenset({'guidance'}))):
            with self.assertRaises(ContractDenied):validate_tool('study.plan.preview',{'minutes':30},self.a,current)
    def test_confirmation_binding_expiry_and_replay(self):
        args={'draft_id':'d1'};used=set()
        def consume(a,n,e):
            if (a,n) in used:return False
            used.add((a,n));return True
        t=issue_confirmation('study.plan.apply',args,self.a,self.a,secret=self.key,now=100)
        for changed,now in (({'draft_id':'d2'},101),(args,400)):
            with self.assertRaises(ContractDenied):confirm(t,'study.plan.apply',changed,self.a,self.a,secret=self.key,now=now,consume=consume)
        with self.assertRaises(ContractDenied):confirm({**t,'signature':'0'*64},'study.plan.apply',args,self.a,self.a,secret=self.key,now=101,consume=consume)
        self.assertEqual(confirm(t,'study.plan.apply',args,self.a,self.a,secret=self.key,now=101,consume=consume),args)
        with self.assertRaises(ContractDenied):confirm(t,'study.plan.apply',args,self.a,self.a,secret=self.key,now=101,consume=consume)
    def test_deterministic_fallback(self):
        self.assertFalse(deterministic('app.guidance',{'topic':'cgpa'},self.a,self.a)['generated'])
        self.assertEqual(deterministic('study.plan.preview',{'minutes':30},self.a,self.a)['kind'],'unavailable')
class Gateway(unittest.TestCase):
    def post(self,model=MODEL,path='/api/generate'):
        LocalModelConnection('127.0.0.1',11434).request('POST',path,body=model_body(model))
    @patch('http.client.HTTPConnection.request')
    def test_direct_transport_and_disabled_lanes(self,send):
        with self.assertRaises(AdmissionDenied):self.post()
        for lane in ('free_promo','discovery','unknown'):
            with self.assertRaises(AdmissionDenied):
                with admitted(lane,MODEL,fence=lambda:None,authorize=lambda:True,maximum=3):self.post()
        with self.assertRaises(AdmissionDenied):
            with scope('paid_academic',MODEL,fence=lambda:None,authorize=lambda:True,maximum=3):self.post()
        send.assert_not_called()
    @patch('http.client.HTTPConnection.request')
    def test_three_phases_and_no_escaped_scope(self,send):
        with admitted('paid_academic',MODEL,fence=lambda:None,authorize=lambda:True,maximum=3):
            for _ in range(3):self.post()
            with self.assertRaises(AdmissionDenied):self.post()
        with self.assertRaises(AdmissionDenied):self.post()
        self.assertEqual(send.call_count,3)
    @patch('http.client.HTTPConnection.request')
    def test_revocation_and_fence_loss(self,send):
        state={'ok':True,'fence':True}
        def fence():
            if not state['fence']:raise RuntimeError('lost')
        with self.assertRaises(AdmissionDenied):
            with admitted('paid_academic',MODEL,fence=fence,authorize=lambda:state['ok'],maximum=3):
                self.post();state['ok']=False;self.post()
        state['ok']=True
        with self.assertRaises(RuntimeError):
            with admitted('paid_academic',MODEL,fence=fence,authorize=lambda:True,maximum=3):
                state['fence']=False;self.post()
        self.assertEqual(send.call_count,1)
    @patch('http.client.HTTPConnection.request')
    def test_staging_and_model_binding(self,send):
        from cwic.model_identity_r180 import MODEL as STAGING_MODEL
        with admitted('staging_benchmark',STAGING_MODEL,fence=lambda:None,authorize=lambda:True,maximum=1):
            with self.assertRaises(AdmissionDenied):self.post('other')
            with self.assertRaises(AdmissionDenied):self.post(path='/api/chat')
            self.post(STAGING_MODEL)
        self.assertEqual(send.call_count,1)
    def test_concurrent_existing_file_reservation(self):
        # Execute the real SQLite admission path with a synthetic DB configuration
        # and budget/resource callbacks. Actual OS lock, no model or DB traffic.
        with tempfile.TemporaryDirectory() as d:
            db=ModuleType('django.db');db.connection=SimpleNamespace(vendor='sqlite',settings_dict={'NAME':str(Path(d)/'shared.sqlite3')})
            budget=ModuleType('accounts.optional_cost_r98');resource=ModuleType('cwic.resource_limits_r98')
            state={'budget':True,'checks':0};results=[]
            def check():
                state['checks']+=1
                if not state['budget']:raise ValueError('budget denied')
            budget.require_optional_budget=check;resource.optional_resource_check=lambda:None
            def attempt():
                try:
                    with admission():results.append('accepted')
                except RuntimeError:results.append('busy')
            from cwic.capacity_rules_m27b import DEFAULT
            from contextlib import nullcontext
            with patch.dict(sys.modules,{'django.db':db,'accounts.optional_cost_r98':budget,'cwic.resource_limits_r98':resource}), patch('cwic.capacity_m27b.current',return_value=(0,DEFAULT)), patch('cwic.capacity_m27b.ticket',side_effect=lambda lane:nullcontext(0)),patch('cwic.capacity_m27b.telemetry'),patch('cwic.capacity_m27b.health_check',side_effect=lambda lane:check()),patch('cwic.model_admission_r96._MODEL_THREADS',threading.BoundedSemaphore(2)):
                with admission() as fence:
                    t=threading.Thread(target=attempt);t.start();t.join(5);self.assertFalse(t.is_alive())
                    self.assertEqual(results,['busy']);self.assertGreaterEqual(state['checks'],3)
                    with synthetic_reservations() as policy,scope('paid_academic',MODEL,fence=fence,authorize=lambda:True,maximum=3,policy=policy,account='a',request_id=str(uuid.uuid4()),request_payload={'q':'test'}):
                        with patch('http.client.HTTPConnection.request') as send:
                            state['budget']=False
                            with self.assertRaisesRegex(ValueError,'budget denied'):self.post()
                            send.assert_not_called();state['budget']=True
                with self.assertRaises(RuntimeError):fence()
                attempt();self.assertEqual(results,['busy','accepted'])
                state['budget']=False
                with self.assertRaisesRegex(ValueError,'budget denied'):
                    with admission():self.fail('admitted despite denied budget')
    def test_inventory_and_wiring(self):
        backend=ROOT/'backend';hits=set()
        for p in backend.rglob('*.py'):
            if p.name.startswith('test_'):continue
            if "'/api/generate'" in p.read_text(encoding='utf-8-sig'):hits.add(p.relative_to(backend).as_posix())
        self.assertEqual(hits,{'cwic/academic_generation_r90.py','cwic/semantic_safety_r131.py','cwic/inference_gateway_r136.py','cwic/career_ai_r139.py','cwic/vision_generation_r187.py','cwic/replacement_benchmark_r187.py'})
        view=(backend/'cwic/academic_assistant_views_r90.py').read_text();cmd=(backend/'cwic/management/commands/cwic_benchmark_model_r99.py').read_text();bench=(backend/'cwic/replacement_benchmark_r187.py').read_text()
        self.assertIn("lane='free_promo' if origin=='free_promo' else 'paid_academic'",view);self.assertIn('with admission(lane, authorize=authorize, account=str(account), request_id=request_id) as fence:',view);self.assertIn('Legacy model benchmark retired',cmd);self.assertIn("OLLAMA_NO_CLOUD='1'",bench);self.assertIn("PORT=11435",bench);self.assertIn('account=str(account)',view);self.assertIn('reserve_student_inference(account,policy', (backend/'cwic/inference_gateway_r136.py').read_text())
