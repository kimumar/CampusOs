"""Portable M35B receipt and actual gateway branch tests (no DB or model)."""
import ast, sys, unittest, uuid
from types import ModuleType,SimpleNamespace
from unittest.mock import Mock,patch
from pathlib import Path
from cwic.reuse_rules_m35b import *
ROOT=Path(__file__).resolve().parents[1]
SECRET='synthetic-secret-at-least-sixteen'; NOW=1760000000
DATA={'excerpt':'','question':'Give 1 arithmetic practice question','mode':'practice','consent':True}
RESULT={'answer':'1. calculate 2*3\nChecked computation: 6','practice_question':'calculate 2*3','evidence':'','source_sha256':None,'source_kind':'general_knowledge','generated':True,'verified':False,'practice_items':[{'kind':'calculation','question':'calculate 2*3','answer':'6','options':[]}]}
POLICY={'model':'test-model','release_commit':'test','normal_tokens':256}
ID=str(uuid.uuid4()); NEW=str(uuid.uuid4())
def bound(**kw):return binding(kw.get('account','a'),kw.get('epoch','e'),kw.get('origin','chat'),kw.get('lane','paid_academic'),kw.get('policy',POLICY),kw.get('data',DATA))
class Receipt(unittest.TestCase):
 def setUp(self):self.b=bound();self.token=issue(SECRET,self.b,ID,RESULT,NOW)
 def test_exact_signed_round_trip(self):
  self.assertLessEqual(len(self.token),260); expiry,original,last,digest=verify(SECRET,self.b,self.token,NOW);self.assertEqual((int(expiry),original,last),(NOW+TTL,ID,ID));self.assertEqual(digest,hashlib.sha256(canonical(RESULT)).hexdigest());self.assertNotIn(RESULT['answer'],self.token);self.assertNotIn(DATA['question'],self.token)
 def test_bound_to_account_epoch_origin_lane_policy_and_exact_payload(self):
  for change in ({'account':'b'},{'epoch':'new'},{'origin':'assistant'},{'lane':'free_promo'},{'policy':{**POLICY,'normal_tokens':128}},{'data':{**DATA,'question':'Give 2 arithmetic practice questions'}},{'data':{**DATA,'mode':'explain'}}):
   with self.subTest(change=change),self.assertRaises(ValueError):verify(SECRET,bound(**change),self.token,NOW)
 def test_expiry_tamper_rotation_and_future(self):
  for token,secret,now in [(self.token,SECRET,NOW+TTL),(self.token,SECRET,NOW-1),(self.token,'different-secret-long-enough',NOW),(self.token[:-1]+('0' if self.token[-1]!='0' else '1'),SECRET,NOW),('x'*261,SECRET,NOW)]:
   with self.assertRaises(ValueError):verify(secret,self.b,token,now)
 def test_replay_preserves_original_digest_and_absolute_expiry(self):
  verified=verify(SECRET,self.b,self.token,NOW);renewed=renew(SECRET,self.b,verified,NEW);self.assertEqual(verify(SECRET,self.b,renewed,NOW+100),(verified[0],ID,NEW,verified[3]));self.assertEqual(renew(SECRET,self.b,verify(SECRET,self.b,renewed,NOW+1),NEW),renewed)
 def test_strict_requests_and_contexts(self):
  self.assertTrue(eligible_request(DATA));self.assertFalse(eligible_request({**DATA,'mode':'explain'}))
  for d in ({**DATA,'excerpt':'private'},{**DATA,'mode':'assess'},{**DATA,'mode':'visual'},{**DATA,'consent':False},{**DATA,'question':'my current timetable'},{**DATA,'question':'Explain course ABC'},{**DATA,'progression':[]},{**DATA,'question':'x'*301}):self.assertFalse(eligible_request(d))
  for args in (({},None,None),(None,{},None),(None,None,[])):self.assertFalse(eligible_request(DATA,*args))
 def test_reject_unverified_source_or_incomplete_results(self):
  for d in ({**RESULT,'answer':'unsupported explanation'},{**RESULT,'practice_items':[]},{**RESULT,'source_sha256':'f'*64},{**RESULT,'source_kind':'document'},{**RESULT,'evidence':'private'},{**RESULT,'verified':True},{**RESULT,'generated':False},{**RESULT,'answer':''},{**RESULT,'answer':'a'*3601},{**RESULT,'drawing':{}},{**RESULT,'practice_items':['a'*15000]}):self.assertIsNone(issue(SECRET,self.b,ID,d,NOW))
 def test_split_only_bounded_receipt_no_payload_mutation(self):
  d={**DATA,'reuse_receipt':self.token};self.assertEqual(split_receipt(d),(DATA,self.token));self.assertIn('reuse_receipt',d)
  for v in (None,'',{},'x'*261):
   with self.assertRaises(ValueError):split_receipt({**DATA,'reuse_receipt':v})
 def test_canonical_rejects_oversize_and_nonfinite(self):
  for v in ('a'*32769,float('nan')):
   with self.assertRaises(ValueError):canonical(v)
class Gateway(unittest.TestCase):
 def setUp(self):
  # Execute actual gateway function, replace only external Django/model modules.
  module=ast.parse((ROOT/'backend/cwic/academic_assistant_views_r90.py').read_text());fn=next(x for x in module.body if isinstance(x,ast.FunctionDef) and x.name=='run_paid')
  self.admission=Mock(side_effect=AssertionError('No model admission on reuse'));self.scope=Mock(side_effect=AssertionError('No compute reservation on reuse'));self.install=Mock(side_effect=AssertionError('No model verification on reuse'))
  self.quota=ModuleType('cwic.ai_quota_m25b');self.quota.reuse_core=Mock(return_value='renewed');self.quota.private_deletion_revision=Mock(return_value=0)
  from cwic import course_context_r183 as real_course
  course=ModuleType('cwic.course_context_r183');course.requested_code=real_course.requested_code;course.checked_context=real_course.checked_context;course._REF=real_course._REF;self.context=course.load_context=Mock(return_value=(None,None))
  prog=ModuleType('cwic.adaptive_progress_r187');prog.request_context=Mock(return_value=None)
  acad=ModuleType('cwic.academic_generation_r90');acad.preflight_context=Mock(return_value={})
  self.mods={'cwic.ai_quota_m25b':self.quota,'cwic.course_context_r183':course,'cwic.adaptive_progress_r187':prog,'cwic.academic_generation_r90':acad}
  self.env={'__package__':'cwic','generation_features':lambda x:None,'configured_policy':lambda:POLICY,'admission':self.admission,'scope':self.scope,'verify_installed':self.install,'PermissionDenied':PermissionError,'QuotaReplay':ValueError}
  exec(compile(ast.Module(body=[fn],type_ignores=[]),'<actual run_paid>','exec'),self.env);self.run=self.env['run_paid']
 def test_authorized_reuse_no_inference_or_capacity(self):
  with patch.dict(sys.modules,self.mods):r=self.run('a',lambda:True,DATA,origin='chat',request_id=ID,reuse_receipt='receipt')
  self.assertEqual(r,{'reuse_approved':True,'reuse_receipt':'renewed'});self.quota.reuse_core.assert_called_once();self.admission.assert_not_called();self.scope.assert_not_called();self.install.assert_not_called()
 def test_current_course_or_partial_result_cannot_reuse(self):
  with patch.dict(sys.modules,self.mods):
   with self.assertRaises(ValueError):self.run('a',lambda:True,DATA,origin='chat',request_id=ID,reuse_receipt='receipt',allow_reuse=False)
   self.context.return_value=({'course':'fixture'},'revision')
   with self.assertRaises(ValueError):self.run('a',lambda:True,DATA,origin='chat',request_id=ID,reuse_receipt='receipt')
  self.quota.reuse_core.assert_not_called();self.admission.assert_not_called()
 def test_authorization_and_failed_receipt_never_fall_through(self):
  with patch.dict(sys.modules,self.mods):
   with self.assertRaises(PermissionError):self.run('a',lambda:False,DATA,origin='chat',request_id=ID,reuse_receipt='receipt')
   self.quota.reuse_core.side_effect=ValueError('expired')
   with self.assertRaises(ValueError):self.run('a',lambda:True,DATA,origin='chat',request_id=ID,reuse_receipt='receipt')
  self.admission.assert_not_called();self.install.assert_not_called()
 def test_context_change_before_reuse(self):
  self.context.side_effect=[(None,None),({'new':'context'},'witness')]
  with patch.dict(sys.modules,self.mods),self.assertRaises(PermissionError):self.run('a',lambda:True,DATA,origin='chat',request_id=ID,reuse_receipt='receipt')
  self.quota.reuse_core.assert_not_called()
class Wiring(unittest.TestCase):
 def test_existing_quota_and_no_new_cache_tables(self):
  s=(ROOT/'backend/cwic/ai_quota_m25b.py').read_text();body=s[s.index('def reuse_core('):s.index('def issue_reuse_receipt(')]
  for x in ('transaction.atomic(durable=True)','_locked_user','_generation_tier','_generation_receipts','reserve_core_locked','_guard_core_window','request_id==last','verify(settings.SECRET_KEY','renew(settings.SECRET_KEY'):self.assertIn(x,body)
  for x in ('reserve_generation_locked','_reserve_global','model_attempt','generate('):self.assertNotIn(x,body)
 def test_document_local_review_and_invalidation(self):
  a=(ROOT/'mobile/lib/screens/campus_ai_r161.dart').read_text();b=(ROOT/'backend/accounts/static/accounts/chat_ui_r161.js').read_text()
  for text in ('_documentDraftExpiry','generationPassageCurrent','hit[\'revision\']','hit[\'document_key\']','v.requireCurrent','_documentDraftKey=null'):self.assertIn(text,a)
  for text in ('documentDraft=null','studyReuse.academic','hit.revision','documentWitness','localStorage.getItem(storeKey)!==noteRaw','await noteAccess(n)'):self.assertIn(text,b)
  self.assertNotIn('if(_documentDraftKey==draftKey',a);self.assertNotIn('if(documentDraft?.key===draftKey',b);self.assertIn('_studyReuse.academic',a)
if __name__=='__main__':unittest.main()
