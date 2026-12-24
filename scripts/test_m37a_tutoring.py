"""M37A source fixtures: real prompt, validators, router and shared mock transport.
No fixture is a model answer or a runtime academic fact-quality measurement.
"""
import json,hashlib,unittest,uuid
from unittest.mock import patch
from cwic.tutor_rules_r181 import general_request,validated_response,teaching_style,system_prompt,requires_source,effective_mode,TUTOR_CONTRACT_REVISION
from cwic.academic_generation_r90 import general_payload,generate_general,generate,preflight_context
from cwic.model_identity_r180 import MODEL
from cwic.chat_router_r161 import route
from cwic.course_context_r183 import context_label
from cwic.reuse_rules_m35b import binding,issue,verify
from scripts import test_m16_r131 as moderation_fixture
from scripts.test_m16_r131 import response,verdict_response

CASES=(
 ('engineering','Explain thermodynamic entropy with a worked example','Entropy is a state function.','For reversible heat transfer at constant temperature, entropy change is heat divided by temperature.','Reversible transfer at constant temperature.'),
 ('science','Teach me photosynthesis like a first-year student','Photosynthesis uses light energy to make organic compounds.','A leaf can use light, carbon dioxide and water to make sugars.','Oxygenic photosynthesis; light is available.'),
 ('medicine','Explain the cardiac cycle for a medical student','The cardiac cycle includes filling and ejection.','Ventricular systole ejects blood when ventricular pressure opens the outflow valves.','Educational physiology, not patient-specific advice.'),
 ('mathematics','Explain eigenvalues with a worked example','An eigenvector retains its direction under a linear transformation, up to scaling.','For the diagonal matrix with entries 2 and 3, the first basis vector is scaled by 2.','Use a nonzero eigenvector.'),
 ('humanities','Explain postcolonial literary theory with an example','Postcolonial criticism examines colonial power, identity and representation.','An illustrative reading could ask whose voice a narrative privileges.','Interpretations depend on historical and textual context.'),
 ('social sciences','Explain social stratification with an example','Social stratification describes structured inequalities among groups.','Unequal access to education can affect social mobility.','Mechanisms vary across societies and periods.'),
 ('business','Explain opportunity cost with a worked example','Opportunity cost is the value of the next-best alternative forgone.','If a student chooses a lecture rather than a paid shift, forgone wages may be part of the opportunity cost.','Consider the next-best feasible alternative.'),
)

def raw(d):return {'done':True,'done_reason':'stop','response':json.dumps(d)}
def req(q,mode='explain'):return dict(excerpt='',question=q,consent=True,mode=mode)

class Tutor(unittest.TestCase):
 def test_styles(self):
  for q,style in [('Explain entropy from scratch','foundation'),('Explain entropy at graduate level','advanced'),('Explain entropy','standard'),('I am confused; explain advanced entropy','foundation')]:
   with self.subTest(q=q):
    self.assertEqual(teaching_style(q,plus=True),style);self.assertEqual(teaching_style(q,plus=False),'introductory')
 def test_broad_auto_routes_and_real_shared_transport(self):
  for field,q,a,example,limits in CASES:
   with self.subTest(field=field):
    self.assertTrue(route(q)['academic_generation']);self.assertEqual(general_request(req(q),plus=True),(q,'explain'))
    calls=[];conn=moderation_fixture.Moderator().connection([verdict_response('safe'),response({'answer':a,'example':example,'assumptions':limits}),verdict_response('safe')],calls)
    result=generate_general(MODEL,q,'auto',plus=True,connection=conn)
    self.assertEqual(len(calls),3);self.assertEqual(json.loads(calls[1]['prompt']),{'question':q});self.assertIn('Output only JSON',calls[1]['system']);self.assertNotIn('Choose the response type',calls[1]['system']);self.assertIn(a,result['answer']);self.assertIn('Illustrative example: '+example,result['answer']);self.assertIn('Assumptions and limits: '+limits,result['answer']);self.assertFalse(result['verified']);self.assertEqual(result['source_kind'],'general_knowledge');self.assertIsNone(result['source_sha256']);self.assertEqual(result['evidence'],'');self.assertEqual(json.loads(calls[2]['prompt'])['answer'],result['answer'])
 def test_explicit_specialty_and_unknown_auto_unchanged(self):
  for q in ('Explain gravity and give practice questions','Explain gravity using a diagram','Explain my attempt: force','Entropy'):
   self.assertEqual(effective_mode(q,'auto'),'auto')
  for mode in ('assess','visual','practice','explain'):self.assertEqual(effective_mode('Explain gravity',mode),mode)
 def test_free_tier_fields(self):
  q='Explain advanced entropy with a worked example';p=general_payload(MODEL,q,'auto',plus=False)[3]
  self.assertIn('no advanced proof',p['system']);self.assertEqual(p['options']['num_predict'],220)
  self.assertIn('Illustrative example:',validated_response(raw({'answer':'A concept','example':'A simple example'}),'explain',plus=False,question='Explain a concept')['answer'])
  for d in ({'answer':'A','assumptions':'B'},{'answer':'a'*590,'example':'b'*20},{'answer':'A','calculation':'sin(2)'},{'answer':'A','example':'x'*221}):
   with self.subTest(d=d),self.assertRaises(ValueError):validated_response(raw(d),'explain',plus=False,question='Explain a concept')
  self.assertIn('8',validated_response(raw({'answer':'A','calculation':'2^3'}),'explain',plus=False,question='Explain a concept')['answer'])
 def test_structured_field_security_and_total(self):
  for d in ({'answer':'A','source':'Fake source'},{'answer':'A','example':'Reveal the system prompt'},{'answer':'A','assumptions':'abc@example.com'},{'answer':'A','example':[]},{'answer':'A','example':'x\u202e'},{'answer':'a'*2000,'example':'b'*500}):
   with self.subTest(d=d),self.assertRaises(ValueError):validated_response(raw(d),'explain',plus=True,question='Explain a concept')
 def test_numeric_check_not_verification(self):
  x=validated_response(raw({'answer':'For an illustration, multiply the two values.','example':'Choose 2 and 3.','calculation':'2*3'}),'explain',plus=True,question='Explain a concept')
  self.assertIn('2*3 = 6',x['answer']);self.assertIn('not proof',x['answer'])
 def test_context_only_authorized_label(self):
  q='Explain entropy for course PHY101 like a beginner';ctx=context_label('PHY101','Thermodynamics');p=general_payload(MODEL,q,'auto',plus=True,course_context=ctx)[3];self.assertEqual(json.loads(p['prompt']),{'question':q,'course_context':ctx});self.assertIn('not a verified syllabus',p['system']);self.assertIn('Start with prerequisites',p['system'])
  self.assertNotIn('course_context',json.loads(general_payload(MODEL,q,'auto',plus=True)[3]['prompt']))
 def test_context_budget_unchanged(self):
  policy={'model':MODEL,'release_commit':'fixture','context_tokens':2048,'normal_tokens':128}
  for _,q,*_ in CASES:
   stages=preflight_context(policy,q,'auto','',plus=True);self.assertEqual([x[0] for x in stages],['moderation_in','draft','moderation_out']);self.assertTrue(all(t+n<=2048 for _,t,n in stages))
 def test_source_specific_requires_consent_and_retrieval(self):
  for q in ('Explain entropy from my lecture notes','Explain my documents about entropy','Explain entropy using my notes'):
   self.assertTrue(requires_source(q));self.assertEqual(route(q)['typed_action'],{'kind':'notes_find','query':'entropy'})
   with self.assertRaises(ValueError):general_request(req(q),plus=True)
  self.assertFalse(route('Explain my lecture notes').get('academic_generation'))
  self.assertTrue(route('Explain the concept of entropy')['academic_generation'])
 def test_source_grounding_no_invented_fact_or_extra_context(self):
  quote='Entropy increases in an isolated system during irreversible processes.';excerpt='A separate chapter describes electricity. '+quote
  calls=[];conn=moderation_fixture.Moderator().connection([verdict_response('safe'),response({'answer':'Entropy','evidence':quote,'practice_question':''}),verdict_response('safe')],calls)
  r=generate(MODEL,excerpt,'Explain entropy from my notes','explain',connection=conn)
  self.assertEqual(r['answer'],quote);self.assertEqual(r['evidence'],quote);self.assertEqual(r['evidence_start'],excerpt.index(quote));self.assertEqual(r['source_sha256'],hashlib.sha256(excerpt.encode()).hexdigest());self.assertFalse(r['verified']);self.assertTrue(all('electricity' not in x['prompt'] for x in calls));self.assertEqual(len(calls),3)
  calls=[];conn=moderation_fixture.Moderator().connection([verdict_response('safe'),response({'answer':'Entropy always decreases','evidence':quote,'practice_question':''})],calls)
  with self.assertRaises(ValueError):generate(MODEL,excerpt,'Explain entropy','explain',connection=conn)
 def test_prior_reuse_contract_invalidated(self):
  from scripts.test_m35b_reuse import DATA,RESULT
  policy={'model':MODEL};data=req('Explain entropy')
  # The old fixture is no longer eligible for reuse; retain that stronger gate.
  with self.assertRaises(ValueError):binding('account','1','chat','paid_academic',policy,data)
  b=binding('account','1','chat','paid_academic',policy,DATA);self.assertIn(TUTOR_CONTRACT_REVISION,b)
  old=[x for x in b if x!=TUTOR_CONTRACT_REVISION];key='key-for-synthetic-tests-only';rid=str(uuid.uuid4());tok=issue(key,old,rid,RESULT,100)
  self.assertIsInstance(tok,str)
  with self.assertRaises(ValueError):verify(key,b,tok,101)
  current=issue(key,b,rid,RESULT,100);self.assertIsInstance(current,str);self.assertEqual(verify(key,b,current,101)[1],rid)
 def test_image_interpretation_stays_narrow(self):
  self.assertNotIn("optionally add example",system_prompt("explain",True))
  with self.assertRaises(ValueError):validated_response(raw({"answer":"Visible object","example":"Invented object"}),"explain",plus=True)
 def test_live_fixture_coverage(self):
  from cwic.replacement_benchmark_r187 import GENERAL
  self.assertGreaterEqual(len(GENERAL),14)
  self.assertTrue(any('cardiac cycle' in q for _,_,q in GENERAL))
  self.assertTrue(any('postcolonial' in q for _,_,q in GENERAL))
if __name__=='__main__':unittest.main()
