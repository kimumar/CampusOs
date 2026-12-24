"""Portable M37B contracts: synthetic responses, no live-model claims."""
import unittest,json
from cwic.tutor_rules_r181 import effective_mode,guided_request,attempt_request,requires_source,validated_response,system_prompt
from cwic.chat_router_r161 import route
from cwic.academic_generation_r90 import general_payload,generate,generate_general,preflight_context
from cwic.model_identity_r180 import MODEL
from scripts.test_m16_r131 import Moderator,response,verdict_response

def raw(d):return {'done':True,'done_reason':'stop','response':json.dumps(d)}
class Guided(unittest.TestCase):
 def test_mode(self):
  for q in ('Quiz me on entropy','Exam practice on photosynthesis','Socratic tutor me on eigenvalues','Prepare me for an exam on social theory'):
   self.assertTrue(guided_request(q));self.assertEqual(effective_mode(q,'auto',plus=True),'practice');self.assertEqual(effective_mode(q,'auto',plus=False),'practice');self.assertTrue(route(q).get('academic_generation'))
   self.assertIn('Do not predict actual examination questions',general_payload(MODEL,q,'auto',plus=True)[3]['system'])
 def test_ambiguity(self):
  for q in ('Quiz me','Exam practice','Help me prepare for my exam','Test me'):
   self.assertFalse(guided_request(q));self.assertFalse(route(q).get('academic_generation'))
  self.assertFalse(attempt_request('Explain my attempt: force'));self.assertFalse(attempt_request('Question Attempt: one Attempt: two'))
 def test_attempt(self):
  q='Explain energy conservation. Attempt: Energy disappears.'
  self.assertTrue(attempt_request(q));self.assertEqual(effective_mode(q,'auto',plus=True),'assess');self.assertNotEqual(effective_mode(q,'auto',plus=False),'assess');self.assertIn('actual current attempt',system_prompt('assess',True,q))
 def test_source_requires_selection(self):
  q='Exam practice on entropy using my notes';self.assertTrue(requires_source(q));self.assertFalse(route(q).get('academic_generation'))
  q='Quiz me on my documents';self.assertTrue(requires_source(q));self.assertFalse(route(q).get('academic_generation'))
  with self.assertRaises(ValueError):general_payload(MODEL,q,'auto',plus=True)
 def test_grounded_cloze(self):
  text='Entropy increases in an isolated system during irreversible processes.';calls=[];conn=Moderator().connection([verdict_response('safe'),response({'answer':'Entropy','evidence':text,'practice_question':'Invented question?'}),verdict_response('safe')],calls)
  result=generate(MODEL,text,'Exam practice on entropy using my notes','practice',connection=conn)
  self.assertEqual(result['practice_question'],'Fill in the blank: ____ increases in an isolated system during irreversible processes.');self.assertEqual(result['answer'],'Entropy');self.assertFalse(result['verified']);self.assertEqual(len(calls),3)
 def test_general_guided_contract(self):
  q='Quiz me on photosynthesis';item={'kind':'recall','question':'Which pigment absorbs light?','answer':'chlorophyll','options':[]};calls=[];conn=Moderator().connection([verdict_response('safe'),response([item]),verdict_response('safe')],calls)
  result=generate_general(MODEL,q,'auto',plus=False,connection=conn);self.assertEqual(result['practice_items'],[item]);self.assertFalse(result['verified']);self.assertEqual(len(calls),3)
  with self.assertRaises(ValueError):validated_response(raw([{**item,'kind':'theory'}]),'practice',plus=False,question=q)
 def test_preflight_compact(self):
  policy={'model':MODEL,'release_commit':'fixture','context_tokens':2048,'normal_tokens':128}
  for q in ('Quiz me on entropy','Explain energy conservation. Attempt: Energy disappears.'):
   stages=preflight_context(policy,q,'auto','',plus=True);self.assertEqual([x[0] for x in stages],['moderation_in','draft','moderation_out']);self.assertTrue(all(t+n<=2048 for _,t,n in stages))
 def test_next_question_editable_bound(self):
  q='Explain energy conservation. Attempt: Energy disappears.';base=dict(feedback='Review conservation.',hint='Consider an isolated system.',correction='Energy is conserved.',next_question='What changes in an isolated system?',difficulty='foundation')
  self.assertEqual(validated_response(raw(base),'assess',plus=True,question=q)['formative_feedback']['difficulty'],'foundation')
  with self.assertRaises(ValueError):validated_response(raw({**base,'next_question':'x'*271}),'assess',plus=True,question=q)
if __name__=='__main__':unittest.main()
