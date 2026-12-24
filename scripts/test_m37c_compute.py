"""M37C source tests, using actual bounded libraries and synthetic account fixtures."""
import json,math,unittest,uuid
from pathlib import Path
from types import ModuleType,SimpleNamespace
from unittest.mock import patch
from cwic.academic_compute_r188 import question_advanced_extension,advanced_message
from cwic.chat_router_r161 import route
from cwic.tutor_rules_r181 import validated_response,system_prompt
from cwic.academic_generation_r90 import preflight_context
from cwic.model_identity_r180 import MODEL
from cwic import chat_service_r161 as chat
ROWS=json.loads((Path(__file__).parent/'fixtures/academic_advanced_m37c.json').read_text())
def raw(data):return {'done':True,'done_reason':'stop','response':json.dumps(data)}
class AdvancedCompute(unittest.TestCase):
 def test_shared_domain_fixtures(self):
  for row in ROWS:
   with self.subTest(q=row['q']):
    result=question_advanced_extension(row['q']);self.assertEqual(result['status'],row['status']);self.assertTrue(result['advanced'])
    if row['status']=='ok':
     self.assertEqual(result['method'],row['method']);self.assertEqual(result.get('unit'),row['unit']);self.assertTrue(math.isclose(result['value'],row['value'],rel_tol=1e-6,abs_tol=1e-30));self.assertIn('Approximate',advanced_message(result))
    else:self.assertNotIn('value',result);self.assertIn('No result is assumed',advanced_message(result))
 def test_routing_paid_and_free_no_generation(self):
  for row in ROWS:
   for plus in (True,False):
    with self.subTest(q=row['q'],plus=plus):
     r=route(row['q'],plus=plus);self.assertFalse(r.get('academic_generation'));self.assertNotIn('tool',r)
     if not plus:self.assertIn('requires current Plus',r['text'])
  self.assertTrue(route('Explain photosynthesis')['academic_generation'])
  self.assertIn('Result: 6',route('2*3')['text'])
 def test_core_allowance_and_reauthorization(self):
  u=SimpleNamespace(pk='u');access=ModuleType('cwic.access056');data={'action':'ask','question':ROWS[0]['q'],'previous':None};rid='12345678-1234-4234-8234-123456789ab0';runner=ModuleType('cwic.academic_assistant_views_r90');runner.run_paid=unittest.mock.Mock(side_effect=AssertionError('Unexpected inference'))
  with patch.dict('sys.modules',{'cwic.access056':access,'cwic.academic_assistant_views_r90':runner}),patch.object(chat,'owner',return_value=u),patch.object(chat,'reserve',return_value={'remaining':5}) as reserve,patch('cwic.capacity_m27b.telemetry') as telemetry:
   for plus in (True,False):
    access.decisions=lambda _: {'paid_access':plus};r=chat.turn(u,data,lambda:True,lambda:False,request_id=rid);self.assertFalse(r['generated']);self.assertIn('Approximate result' if plus else 'requires current Plus',r['answer']);reserve.assert_called_once_with(u,request_id=rid,payload=data);reserve.reset_mock()
   access.decisions=unittest.mock.Mock(side_effect=[{'paid_access':True},{'paid_access':False}]);
   with self.assertRaises(PermissionError):chat.turn(u,data,lambda:True,lambda:False,request_id=rid)
   runner.run_paid.assert_not_called()
   self.assertEqual(telemetry.call_args_list,[unittest.mock.call('paid_academic','backend_logical'),unittest.mock.call('free_promo','backend_logical')])
 def test_model_selected_check_and_limits(self):
  q='Calculate acceleration with units';r=validated_response(raw({'answer':'Illustration with explicitly supplied quantities.','calculation':ROWS[6]['q']}),'explain',plus=True,question=q)
  self.assertIn('not proof of interpretation',r['answer']);self.assertIn('6 N',r['answer']);self.assertIn('not independently established',r['answer'])
  for row in ROWS:
   if row['status']!='ok':
    with self.subTest(q=row['q']),self.assertRaises(ValueError):validated_response(raw({'answer':'A calculation','calculation':row['q']}),'explain',plus=True,question=q)
  for plus,question in [(False,q),(True,None)]:
   with self.assertRaises(ValueError):validated_response(raw({'answer':'A calculation','calculation':ROWS[0]['q']}),'explain',plus=plus,question=question)
 def test_prompt_context_and_source_boundaries(self):
  q='Calculate the work done by a variable force';p=system_prompt('explain',True,q);self.assertIn('formula applicability',p);self.assertIn('Do not claim formula validity',p);self.assertNotIn('differentiate x^2',system_prompt('explain',False,q))
  policy={'model':MODEL,'release_commit':'fixture','context_tokens':2048,'normal_tokens':128}
  self.assertTrue(all(t+n<=2048 for _,t,n in preflight_context(policy,q,'auto','',plus=True)))
  self.assertFalse(route('Calculate work from my lecture notes',plus=True).get('academic_generation'))
if __name__=='__main__':unittest.main()
