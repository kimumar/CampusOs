"""Portable cooperation tests: real router and service with mocked external gates, never a model."""
import sys, unittest, uuid
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock, patch
from contextlib import ExitStack
from pathlib import Path
from cwic import chat_service_r161 as chat
from cwic.chat_router_r161 import route
from cwic.assistant_contract_r136 import Authority, ContractDenied
from cwic.tutor_rules_r181 import general_request

class Cooperation(unittest.TestCase):
    def setUp(self):
        self.u=SimpleNamespace(pk='a',browser_security_epoch='1');self.paid=True;self.available=True;self.allow=True
        self.auth=Authority('a','1',frozenset({'guidance','courses','gigs','opportunities','study'}))
        access=ModuleType('cwic.access056');access.decisions=lambda u:{'paid_access':self.paid}
        gate=ModuleType('cwic.feature_gateway_r158');gate.generation_owner=lambda u,lane:u if self.allow and ((lane=='chat')==self.paid) else None
        quota=ModuleType('cwic.ai_quota_m25b');quota.free_promo_capacity_ready=lambda **kw:self.available
        runner=ModuleType('cwic.academic_assistant_views_r90');runner.run_paid=Mock(side_effect=self.generate)
        stack=ExitStack();self.addCleanup(stack.close);stack.enter_context(patch.dict(sys.modules,{'cwic.access056':access,'cwic.feature_gateway_r158':gate,'cwic.academic_assistant_views_r90':runner,'cwic.ai_quota_m25b':quota}));self.run=runner.run_paid;self.runner=runner
        # Sampling depends on a random UUID suffix; keep telemetry I/O outside this portable fixture.
        # Real telemetry and database admission retain their separate runtime acceptance.
        from cwic import capacity_m27b
        self.telemetry=stack.enter_context(patch.object(capacity_m27b,'sampled_logical_metric'))
        stack.enter_context(patch.object(chat,'owner',return_value=self.u));stack.enter_context(patch.object(chat,'authority',side_effect=lambda u:self.auth));self.reserve=stack.enter_context(patch.object(chat,'reserve',return_value={'remaining':29}));self.read=stack.enter_context(patch.object(chat,'deterministic',return_value={'kind':'career_results','results':[{'title':'Verified fixture'}]}))
    def generate(self,account,authorize,data,*,origin,request_id,allow_reuse=True):
        if not authorize():raise PermissionError('changed')
        general_request(data,plus=origin=='chat')
        # Actual Free feature contract previously rejected auto mode.
        if origin=='free_promo':
            self.assertIn(data['mode'],('explain','practice'))
        return {'answer':'Draft explanation','evidence':'','source_sha256':None,'source_kind':'general_knowledge'}
    def ask(self,q,consent=True,prior=None,key=None,auth=lambda:True,gen=lambda:True):
        return chat.turn(self.u,{'action':'ask','question':q,'previous':prior,'consent':consent},auth,gen,request_id=key or str(uuid.uuid4()))
    def test_complete_deterministic_with_consent(self):
        for q in ('hello','calculate 6 * 7','calculate 6 * 7 and explain the result','show my courses','show them again'):
            r=self.ask(q,prior='courses');self.assertFalse(r['generated'])
        self.assertEqual(self.reserve.call_count,5);self.run.assert_not_called()
    def test_mixed_only_unresolved_part_and_one_identity(self):
        key=str(uuid.uuid4());q='Calculate 6 * 7 and explain multiplication'
        r=self.ask(q,False,key=key);self.assertIn('Result: 42',r['answer']);self.assertTrue(r['generation_offer']);self.reserve.assert_called_once_with(self.u,consume=False);self.run.assert_not_called();self.reserve.reset_mock()
        r=self.ask(q,key=key);self.assertIn('Result: 42',r['answer']);self.assertIn('Unverified academic explanation',r['answer']);self.assertFalse(r['verified']);self.assertEqual(self.run.call_args.args[2]['question'],'explain multiplication');self.assertFalse(self.run.call_args.kwargs['allow_reuse']);self.assertEqual(self.run.call_args.kwargs['request_id'],key);self.reserve.assert_called_once_with(self.u,consume=False)
    def test_unresolved_single_send(self):
        key=str(uuid.uuid4());r=self.ask('Explain photosynthesis',key=key);self.assertTrue(r['generated']);self.assertEqual(self.run.call_count,1);self.assertEqual(self.run.call_args.kwargs['request_id'],key);self.reserve.assert_called_once_with(self.u,consume=False)
    def test_free_reuse_with_no_residual_capacity(self):
        self.paid=False;self.available=False
        with self.assertRaises(PermissionError):
            chat.turn(self.u,{'action':'ask','question':'Explain physics','previous':None,'consent':True,'reuse_receipt':'fixture'},lambda:True,lambda:True,request_id=str(uuid.uuid4()))
        self.run.assert_not_called();self.reserve.assert_not_called()
    def test_receipt_cannot_override_deterministic_route(self):
        r=chat.turn(self.u,{'action':'ask','question':'Calculate 6 * 7','previous':None,'consent':True,'reuse_receipt':'fixture'},lambda:True,lambda:True,request_id=str(uuid.uuid4()))
        self.assertFalse(r['generated']);self.assertIn('42',r['answer']);self.run.assert_not_called()
    def test_free_automatic_mode_is_logical_only(self):
        self.paid=False
        for q in ('Explain photosynthesis','Generate practice questions about physics'):
            r=self.ask(q);self.assertFalse(r['generated']);self.assertFalse(r['generation_offer'])
        self.run.assert_not_called();self.assertEqual(self.reserve.call_count,2)
    def test_free_residual_exhausted(self):
        self.paid=False;self.available=False
        self.assertFalse(self.ask('Explain physics')['generated'])
        self.run.assert_not_called();self.reserve.assert_called_once()
    def test_tier_change_during_generation(self):
        def revoke(*args,**kw):self.paid=False;return {'answer':'private'}
        self.run.side_effect=revoke
        with self.assertRaises(PermissionError):self.ask('Explain physics')
        self.reserve.assert_not_called()
    def test_denial_and_no_consent(self):
        self.assertFalse(self.ask('Explain physics',False)['generated']);self.reserve.reset_mock()
        with self.assertRaises(PermissionError):self.ask('Explain physics',gen=lambda:False)
        with self.assertRaises(PermissionError):self.ask('Explain physics',auth=lambda:False)
        self.reserve.assert_not_called();self.run.assert_not_called()
    def test_career_no_model_even_if_empty_or_denied(self):
        for q in ('find engineering jobs','recommend opportunities for me','what remote jobs are available?','can you recommend remote jobs?','find internships for engineering'):
            self.assertFalse(self.ask(q)['generated'])
        self.read.side_effect=ContractDenied('unavailable');self.assertFalse(self.ask('find engineering jobs')['generated']);self.paid=False;self.assertFalse(self.ask('find engineering jobs')['generated']);self.run.assert_not_called()
    def test_mixed_private_or_ambiguous_never_escalates(self):
        for q in ('explain gravity and show my courses','show my friend’s courses','yes','calculate 6 * 7 and explain my courses'):
            self.assertFalse(self.ask(q)['generated'])
        self.run.assert_not_called();self.read.assert_not_called()
    def test_unsafe_mixed_not_forwarded(self):
        with self.assertRaises(ValueError):self.ask('Calculate 6 * 7 and explain how to steal passwords')
        self.run.assert_not_called()
    def test_direct_general_explanation_still_uses_logical_first(self):
        for mode in ('auto','explain'):
            payload={'action':'generate','question':'Calculate 6 * 7','excerpt':'','mode':mode,'consent':True}
            r=chat.turn(self.u,payload,lambda:True,lambda:True,request_id=str(uuid.uuid4()));self.assertFalse(r['generated']);self.assertIn('Result: 42',r['answer'])
        self.run.assert_not_called();self.assertEqual(self.reserve.call_count,2)
    def test_readiness_avoids_model_probe_when_allowance_exhausted(self):
        from cwic.capacity_rules_m27b import DEFAULT
        capacity=ModuleType('cwic.capacity_m27b');capacity.current=lambda:(0,DEFAULT)
        self.runner.readiness=Mock(return_value=(True,True))
        self.reserve.return_value={'remaining':1,'generation':{'enabled':True,'daily_remaining':0,'monthly_remaining':200}}
        with patch.dict(sys.modules,{'cwic.capacity_m27b':capacity}):
            result=chat.status(self.u);self.assertTrue(result['generation_eligible']);self.assertFalse(result['generation_ready']);self.runner.readiness.assert_not_called()
            self.reserve.return_value['generation']['daily_remaining']=1
            self.assertTrue(chat.status(self.u)['generation_ready']);self.runner.readiness.assert_called_once()
    def test_undefined_arithmetic_no_model(self):
        self.assertFalse(self.ask('calculate 1 / 0 and explain division')['generated']);self.run.assert_not_called()

class Wiring(unittest.TestCase):
    def test_existing_gateway_and_client_identity(self):
        root=Path(__file__).resolve().parents[1]
        mobile=(root/'mobile/lib/screens/campus_ai_r161.dart').read_text();web=(root/'backend/accounts/static/accounts/chat_ui_r161.js').read_text()
        self.assertIn('if(automaticConsent&&!AcademicAssistantR90.recoveryRequest(q))',mobile);self.assertIn("data.action==='ask'?{action:data.action,question:data.question,previous:data.previous,...(data.research_consent===true?{research_consent:true}:{})}:data",web)
        self.assertIn("'turn':identity",mobile)
        self.assertNotIn("'turn':data});_pendingRequestId=AuthApi.newIdempotencyKey();\n        result=",mobile)
        quota=(root/'backend/cwic/inference_budget_r158.py').read_text();self.assertIn('reserve_core_locked(user,request_id,now,request_payload)',quota);self.assertIn('reserve_generation_locked(user,lane,request_id,now,request_payload)',quota)
        career=(root/'backend/cwic/career_assistant_r137.py').read_text();self.assertNotIn('run_paid(',career);self.assertNotIn('LocalModelConnection',career)
