"""M38A tests: actual bounded arithmetic, generated drafts and existing chat gate."""
import json,math,unittest,uuid
from pathlib import Path
from types import ModuleType,SimpleNamespace
from unittest.mock import Mock,patch
from cwic.academic_compute_r188 import question_verification,verification_message,ComputeError
from cwic.chat_router_r161 import route
from cwic.tutor_rules_r181 import validated_response,system_prompt
from cwic.academic_generation_r90 import preflight_context,generate_general
from cwic.model_identity_r180 import MODEL
from cwic import chat_service_r161 as chat
from scripts.test_m37a_tutoring import moderation_fixture,verdict_response,response
ROWS=json.loads((Path(__file__).parent/'fixtures/academic_verification_m38a.json').read_text())
def raw(d):return {'done':True,'done_reason':'stop','response':json.dumps(d)}
class Verification(unittest.TestCase):
 def test_shared_claim_vectors(self):
  for row in ROWS:
   with self.subTest(q=row['q']):
    r=question_verification(row['q'],plus=True);self.assertEqual(r['status'],row['status']);self.assertTrue(r['verification'])
    if row['value'] is None:self.assertNotIn('value',r)
    else:self.assertTrue(math.isclose(r['value'],row['value'],rel_tol=1e-6,abs_tol=0));self.assertEqual(r.get('unit'),row['unit'])
    self.assertTrue(verification_message(r));self.assertNotIn('verified final answer',verification_message(r))
    self.assertEqual(question_verification(row['q'],plus=False)['status'],'restricted')
 def test_no_inference_or_unrestricted_dispatch(self):
  for row in ROWS:
   for plus in (True,False):
    r=route(row['q'],plus=plus);self.assertFalse(r.get('academic_generation'));self.assertNotIn('tool',r)
    if not plus:self.assertIn('requires current Plus',r['text'])
  self.assertTrue(route('Explain photosynthesis')['academic_generation'])
 def test_shared_core_and_tier_recheck(self):
  u=SimpleNamespace(pk='u');access=ModuleType('cwic.access056');data={'action':'ask','question':'verify 2*3; result: 5','previous':None};rid=str(uuid.uuid4());runner=ModuleType('cwic.academic_assistant_views_r90');runner.run_paid=Mock(side_effect=AssertionError('No inference'))
  with patch.dict('sys.modules',{'cwic.access056':access,'cwic.academic_assistant_views_r90':runner}),patch.object(chat,'owner',return_value=u),patch.object(chat,'reserve',return_value={'remaining':5}) as reserve:
   for plus in (True,False):
    access.decisions=lambda _: {'paid_access':plus};r=chat.turn(u,data,lambda:True,lambda:False,request_id=rid);self.assertFalse(r['generated']);self.assertIn('Claim disagrees' if plus else 'requires current Plus',r['answer']);reserve.assert_called_once_with(u,request_id=rid,payload=data);reserve.reset_mock()
   access.decisions=Mock(side_effect=[{'paid_access':True},{'paid_access':False}]);
   with self.assertRaises(PermissionError):chat.turn(u,data,lambda:True,lambda:False,request_id=rid)
   runner.run_paid.assert_not_called()
 def test_wrong_model_numeric_claim_not_displayed(self):
  for claim in ('verify 2*3; result: 99','verify 2*3; result: 6','2*3'):
   result=validated_response(raw({'answer':'Answer: 99.','example':'99 is the answer.','assumptions':'99','calculation':claim}),'explain',plus=True,question='Explain a multiplication example')
   self.assertNotIn('99',result['answer']);self.assertIn('6',result['answer']);self.assertIn('not independently established',result['answer'])
 def test_wrong_formula_and_wrong_original_equation(self):
  pairs=[('calculate 2*3','verify 2*4; result: 8','student setup: 6'),('solve x^2=4','verify root x=3 in x^2=9','x = -2, 2'),('calculate m*a where m=2 kg, a=3 m/s^2 in N','verify calculate m*a^2 where m=2 kg, a=3 m/s^2 in N; result: 18 N','6 N')]
  for q,claim,want in pairs:
   with self.subTest(q=q):
    result=validated_response(raw({'answer':'Wrong answer.','calculation':claim}),'explain',plus=True,question=q);self.assertIn('does not match',result['answer']);self.assertIn(want,result['answer']);self.assertNotIn('Wrong answer',result['answer'])
 def test_root_residuals_and_unit_disagreement(self):
  for q,claim,want in [('Solve x^2=4','verify root x=3 in x^2=4','residual = 5'),('Calculate force in N','verify 2*3; result: 6','requested output unit'),('Calculate energy in J','verify calculate m*a where m=2 kg, a=3 m/s^2 in N; result: 6 N','requested output unit'),('Check this formula','verify root x=0 in (1/x)^0=1','No result is assumed')]:
   with self.subTest(q=q):
    r=validated_response(raw({'answer':'99','calculation':claim}),'explain',plus=True,question=q);self.assertIn(want,r['answer']);self.assertNotIn('99',r['answer'])
 def test_recheck_corrected_polynomial_roots(self):
  r=question_verification("verify root x=3 in x^2=4",plus=True);self.assertEqual(r["candidates"],[-2.,2.]);self.assertIn("Rechecked polynomial candidates: x = -2, 2",verification_message(r))
  r=question_verification("verify root x=-2 in sqrt(x^2)=x",plus=True);self.assertEqual(r["candidates"],[])
 def test_assessment_suppresses_conflicting_feedback(self):
  d={'feedback':'99 correct','hint':'99','correction':'99','next_question':'Try 99','difficulty':'extend','calculation':'verify 2*3; result: 99'}
  r=validated_response(raw(d),'assess',plus=True,question='Calculate 2*3 Attempt: 99');self.assertNotIn('99',r['answer']);self.assertNotIn('formative_feedback',r);self.assertEqual(r['practice_question'],'');self.assertIn('6',r['answer'])
 def test_tier_and_schema(self):
  for plus,question in [(False,'Calculate 2*3'),(True,None)]:
   with self.assertRaises(ValueError):validated_response(raw({'answer':'draft','calculation':'verify 2*3; result: 6'}),'explain',plus=plus,question=question)
  with self.assertRaises(ValueError):validated_response(raw({'answer':'draft','calculation':'sqrt(-1)^0'}),'explain',plus=True,question='Calculate an expression')
 def test_model_uses_one_existing_gateway_and_moderates_corrected_output(self):
  q='Calculate force using mass and acceleration';calls=[]
  conn=moderation_fixture.Moderator().connection([verdict_response('safe'),response({'answer':'99 N','calculation':'verify calculate m*a where m=2 kg, a=3 m/s^2 in N; result: 99 N'}),verdict_response('safe')],calls)
  r=generate_general(MODEL,q,'auto',plus=True,connection=conn);self.assertEqual(len(calls),3);self.assertFalse(r['verified']);self.assertTrue(r['generated']);self.assertIn('6 N',r['answer']);self.assertNotIn('99 N',r['answer']);self.assertEqual(json.loads(calls[2]['prompt'])['answer'],r['answer'])
  self.assertIn('verify root',system_prompt('explain',True,q));self.assertNotIn('verify root',system_prompt('explain',False,q))
  policy={'model':MODEL,'release_commit':'fixture','context_tokens':2048,'normal_tokens':128}
  self.assertTrue(all(t+n<=2048 for _,t,n in preflight_context(policy,q,'auto','',plus=True)))
if __name__=='__main__':unittest.main()
