"""Focused portable context and transport tests; no actual model or ORM."""
import hashlib,json,unittest
from pathlib import Path
from unittest.mock import patch
from cwic.grounded_draft_r130 import compact_reference
from cwic.academic_generation_r90 import grounded_payload,general_payload,generate,preflight_context
from cwic.inference_gateway_r136 import bound_text_context,bound_payload_context,AdmissionDenied
from cwic.model_identity_r180 import MODEL
from cwic.adaptive_progress_r187 import progression
from cwic.course_context_r183 import context_label
from scripts.test_m16_r131 import Moderator,response,verdict_response
ROOT=Path(__file__).resolve().parents[1]
class Context(unittest.TestCase):
 def setUp(self):
  self.relevant='Momentum is conserved when the net external force is zero.'
  self.excerpt='Photosynthesis converts sunlight to chemical energy. '+self.relevant+' A different chapter describes soil formation.'
 def test_relevance_exact_offset_and_no_unrelated(self):
  selected,start=compact_reference(self.excerpt,'Explain momentum');self.assertEqual(selected,self.relevant);self.assertEqual(self.excerpt[start:start+len(selected)],selected)
  with self.assertRaises(ValueError):compact_reference(self.excerpt,'Explain algebra')
 def test_no_partial_sentence_or_unbounded_utf8(self):
  with self.assertRaises(ValueError):compact_reference('Momentum '+'界'*800+'.','Explain momentum')
  with self.assertRaises(ValueError):compact_reference(self.relevant,'Explain momentum',max_bytes=45)
  with self.assertRaises(ValueError):compact_reference(self.excerpt,'Explain momentum',max_bytes=1001)
 def test_complete_qualifier_and_not_splice(self):
  e='Momentum is not conserved when the external impulse is nonzero. A different topic is thermodynamics.'
  self.assertEqual(compact_reference(e,'Explain momentum')[0],e.split('. ')[0]+'.')
  with self.assertRaises(ValueError):compact_reference(self.excerpt+' student@example.com','Explain momentum')
 def test_generation_and_moderation_only_selected_and_original_digest(self):
  calls=[];fixture=response({'answer':'Momentum','evidence':self.relevant,'practice_question':''})
  conn=Moderator().connection([verdict_response('safe'),fixture,verdict_response('safe')],calls)
  result=generate(MODEL,self.excerpt,'Explain momentum','explain',connection=conn)
  self.assertEqual(len(calls),3)
  self.assertEqual(json.loads(calls[0]['prompt'])['excerpt'],self.relevant)
  self.assertEqual(json.loads(calls[1]['prompt'])['excerpt'],self.relevant)
  self.assertTrue(all('Photosynthesis' not in x['prompt'] for x in calls))
  self.assertEqual(result['source_sha256'],hashlib.sha256(self.excerpt.encode()).hexdigest());self.assertEqual(result['evidence_start'],self.excerpt.index(self.relevant));self.assertFalse(result['verified'])
 def test_unsent_evidence_rejected(self):
  other=self.excerpt.split('. ')[0]+'.';calls=[]
  conn=Moderator().connection([verdict_response('safe'),response({'answer':'Photosynthesis','evidence':other,'practice_question':''})],calls)
  with self.assertRaises(ValueError):generate(MODEL,self.excerpt,'Explain momentum','explain',connection=conn)
  self.assertEqual(len(calls),2)
 def test_general_exact_allowlist_and_aggregate(self):
  ctx=context_label('PHY101','Physics');q='Explain momentum in course PHY101. Attempt: force.'
  p=general_payload(MODEL,q,'assess',plus=True,course_context=ctx,practice_history=progression(['again','confident','confident']))[3]
  data=json.loads(p['prompt']);self.assertEqual(set(data),{'question','course_context','practice_difficulty'});self.assertNotIn('ratings',data['practice_difficulty']);self.assertEqual(data['course_context'],ctx)
  with self.assertRaises(PermissionError):general_payload(MODEL,'Explain momentum','explain',plus=False,course_context=ctx)
 def test_free_output_smaller(self):
  free=general_payload(MODEL,'Explain momentum','explain',plus=False)[3];paid=general_payload(MODEL,'Explain momentum','explain',plus=True)[3]
  self.assertLess(free['options']['num_predict'],paid['options']['num_predict']);self.assertEqual(grounded_payload(MODEL,self.excerpt,'Explain momentum','explain',plus=False)[2]['options']['num_predict'],220)
 def test_combined_budget_and_policy(self):
  self.assertEqual(bound_text_context('a','界',{'num_ctx':140,'num_predict':8}),132)
  with self.assertRaises(AdmissionDenied):bound_text_context('a','界',{'num_ctx':139,'num_predict':8})
  p=general_payload(MODEL,'Explain momentum','explain',plus=True)[3];policy={'release_commit':'fixture','model':MODEL,'context_tokens':2048,'normal_tokens':128}
  self.assertEqual(bound_payload_context(p,policy)['num_predict'],128)
  with self.assertRaises(AdmissionDenied):preflight_context({**policy,'context_tokens':512},'Explain momentum','explain','',plus=True)
  preflight_context(policy,'Explain momentum','explain','',plus=True)
 def test_privacy_and_dispatch_wiring(self):
  mobile=(ROOT/'mobile/lib/screens/campus_ai_r161.dart').read_text();browser=(ROOT/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();auth=(ROOT/'mobile/lib/services/auth_api.dart').read_text();view=(ROOT/'backend/cwic/academic_assistant_views_r90.py').read_text()
  local=mobile[mobile.index('Future<void> _generateFromDocument'):mobile.index('Future<void> _recallMemory')];self.assertIn('generationPassageCurrent',local);self.assertIn('beforeSend:',local);self.assertNotIn('ChatHistoryR161.append',local);self.assertIn('Authorize one document passage?',local)
  self.assertLess(auth.index('beforeSend?.call();'),auth.index('final response = await _sendBounded(request, timeout:'))
  local=browser[browser.index("if($('memory-generate'))"):browser.index("if($('memory-form'))")];self.assertIn('localStorage.getItem(storeKey)!==noteRaw',local);self.assertIn('window.confirm',local);self.assertNotIn('persist(',local);self.assertIn("documentMode=v.guidedQuestion(q)?'practice':'explain'",local);self.assertIn("excerpt:hit.text,question:q,mode:documentMode,consent:true",local);self.assertLess(local.index("window.confirm(`Authorize one document passage?"),local.index("excerpt:hit.text,question:q,mode:documentMode,consent:true"));self.assertIn("await verifyDocCourse();current();",local)
  self.assertLess(view.index('preflight_context(policy'),view.index('with admission(lane, authorize=authorize, account=str(account), request_id=request_id)'))
if __name__=='__main__':unittest.main()
