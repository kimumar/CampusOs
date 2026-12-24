"""Executable architecture regressions: no runtime activation or network calls."""
import json, unittest, uuid
from decimal import Decimal
from unittest.mock import patch
from types import SimpleNamespace, ModuleType
from cwic.academic_compute_r188 import evaluate, ComputeError
from cwic.chat_router_r161 import route
from cwic.geometry_r187 import plot
from cwic.tutor_rules_r181 import validated_response
from cwic import chat_service_r161 as chat
from cwic.visual_rules_r180 import validate

class SharedIntelligence(unittest.TestCase):
    def test_general_math(self):
        for q,expected in [('2+3*4','14'),('(2+3)*4','20'),('Calculate 12% of 800','96'),('2^3+4','12'),('sqrt(81)','9'),('cos(0)','1'),('exp(0)','1')]:
            self.assertIn('Result: '+expected,route(q)['text'])
        self.assertEqual(evaluate('1/2'),Decimal('0.5'))
    def test_unsupported_code_and_cost_bounds(self):
        for q in ('__import__("os")','(1).__class__','[1,2]','2**1000000','1/0','sqrt(-1)','10**100*10','(2**100)**100','(lambda:1)()','x','1e9999999','sin(1,2)'):
            with self.subTest(q=q), self.assertRaises(ComputeError):evaluate(q)
    def test_concept_not_private_feature(self):
        for q in ('Explain opportunity cost','Explain how memory recall works','What is the role of an assignment operator in Python?','Explain my assignment on thermodynamics','Explain photosynthesis','What are economic events?'):
            with self.subTest(q=q):
                r=route(q,'gigs');self.assertTrue(r.get('academic_generation'));self.assertNotIn('tool',r)
        self.assertEqual(route('show my courses')['tool'],'academic.courses.read')
        self.assertEqual(route('Find internships for engineering')['args']['query'],'engineering')
        self.assertEqual(route('show my withdrawal status')['tool'],'finance.withdrawals.read')
        self.assertNotIn('tool',route('withdraw money'))
    def test_generic_plot(self):
        req={'operation':'plot','x_min':-2,'x_max':2,'y_min':-10,'y_max':10}
        for e in ('x^3','exp(x)','cos(x)','sqrt(x)','1/x','x^4-2*x^2'):
            with self.subTest(e=e):
                result=plot({**req,'expression':e});self.assertEqual(result,validate(result));self.assertTrue(any(x['color']=='blue' for x in result['objects']))
        # No line should cross the central undefined reciprocal point.
        result=plot({**req,'expression':'1/x'})
        self.assertFalse(any(o['kind']=='line' and o['color']=='blue' and min(o['x1'],o['x2'])<320<max(o['x1'],o['x2']) for o in result['objects']))
        with self.assertRaises(ValueError):plot({**req,'expression':'__import__(x)'})
    def test_model_uses_same_utilities(self):
        raw=lambda d:{'done':True,'done_reason':'stop','response':json.dumps(d)}
        r=validated_response(raw({'answer':'Use the given values.','calculation':'(2+3)*4'}),'explain',plus=True)
        self.assertIn('= 20',r['answer']);self.assertIn('not proof',r['answer'])
        with self.assertRaises(ValueError):validated_response(raw({'answer':'Run this','calculation':'open(1)'}),'explain',plus=True)
        d={'operation':'plot','expression':'cos(x)','x_min':-2,'x_max':2,'y_min':-2,'y_max':2}
        self.assertEqual(validated_response(raw(d),'visual',plus=True)['drawing'],plot(d))
        with self.assertRaises(ValueError):validated_response(raw(d),'visual',plus=False)
    def test_historical_display_does_not_invent_commission_terms(self):
        from accounts.business_acquisition_rules_m26a import historical_remaining_renewals,UNIVERSITY_AD_POLICY_V3
        from accounts.university_ad_config_rules_r176 import DEFAULT
        m={'commission_policy_version':UNIVERSITY_AD_POLICY_V3}
        self.assertIsNone(historical_remaining_renewals(m,1))
        self.assertEqual(historical_remaining_renewals({**m,'university_ad_terms':{**DEFAULT,'renewal_limit':9}},2),8)
        self.assertIsNone(historical_remaining_renewals({**m,'university_ad_terms':DEFAULT,'remaining_renewals':9},1))
        self.assertEqual(historical_remaining_renewals({**m,'remaining_renewals':4},1),4)
    def test_model_selects_bounded_response_mode(self):
        raw=lambda d:{'done':True,'done_reason':'stop','response':json.dumps(d)}
        r=validated_response(raw({'mode':'explain','content':{'answer':'A concept','calculation':'2^3'}}),'auto',plus=False)
        self.assertIn('= 8',r['answer'])
        p={'operation':'plot','expression':'x^3','x_min':-2,'x_max':2,'y_min':-8,'y_max':8}
        self.assertEqual(validated_response(raw({'mode':'visual','content':p}),'auto',plus=True)['drawing'],plot(p))
        for mode in ('visual','assess','auto','finance.withdrawals.read'):
            with self.assertRaises(ValueError):validated_response(raw({'mode':mode,'content':p}),'auto',plus=False)
    def test_consent_auto_route_reuses_generation(self):
        # Mock the shared runner only; actual admission stays disabled.
        u=SimpleNamespace(pk='u');access=ModuleType('cwic.access056');access.decisions=lambda u:{'paid_access':True}
        gate=ModuleType('cwic.feature_gateway_r158');gate.generation_owner=lambda u,lane:u if lane=='chat' else None
        runner=ModuleType('cwic.academic_assistant_views_r90');runner.run_paid=lambda *a,**kw:None
        data={'action':'ask','question':'Explain photosynthesis','previous':'courses'};rid=str(uuid.uuid4())
        with patch.dict('sys.modules',{'cwic.access056':access,'cwic.feature_gateway_r158':gate,'cwic.academic_assistant_views_r90':runner}),patch.object(chat,'owner',return_value=u),patch.object(chat,'reserve',return_value={'remaining':30}) as reserve,patch.object(runner,'run_paid',return_value={'answer':'Plants use light.','evidence':'','source_sha256':None,'source_kind':'general_knowledge'}) as run:
            offer=chat.turn(u,data,lambda:True,lambda:True,request_id=rid)
            self.assertTrue(offer['generation_offer']);reserve.assert_called_once_with(u,consume=False);run.assert_not_called();reserve.reset_mock()
            with self.assertRaises(PermissionError):chat.turn(u,{**data,'consent':True},lambda:True,lambda:False,request_id=rid)
            run.assert_not_called();reserve.assert_not_called()
            result=chat.turn(u,{**data,'consent':True},lambda:True,lambda:True,request_id=rid)
            self.assertTrue(result['generated']);self.assertFalse(result['verified']);self.assertEqual(run.call_args.args[2],{'question':data['question'],'excerpt':'','mode':'auto','consent':True})
            self.assertEqual(run.call_args.kwargs['request_id'],rid);reserve.assert_called_once_with(u,consume=False)

if __name__=='__main__':unittest.main()
