"""Scoped executable feature admission and consent tests; synthetic account fixtures."""
import unittest,sys
from types import SimpleNamespace,ModuleType
from unittest.mock import patch
from pathlib import Path
from cwic.academic_feature_r162 import public_origin,feature_request,feature_access,sample,labels
from cwic.feature_gateway_r158 import generation_features,generation_owner
from cwic.academic_generation_r90 import validate_output
ROOT=Path(__file__).resolve().parents[1]
EXCERPT='Water freezes at zero degrees Celsius at standard atmospheric pressure.'
class Adapters(unittest.TestCase):
 def test_all_origins_and_static_samples(self):
  for origin in labels:
   self.assertEqual(public_origin(origin),origin);self.assertIn('study',generation_features(origin));self.assertIn('academic_coach',generation_features(origin));self.assertFalse(sample(origin)['generated']);self.assertTrue(sample(origin)['answer'])
  for origin in ('chat','discovery','finance',None,{}):
   with self.assertRaises(ValueError):public_origin(origin)
 def test_consent_mode_bounds(self):
  base=dict(excerpt=EXCERPT,question='At what temperature?',mode='explain',consent=True)
  for origin in labels:
   data={**base,'mode':'practice' if origin in ('mock','recall') else 'explain'};self.assertEqual(feature_request(origin,data)[0],EXCERPT)
  for data in ({**base,'consent':False},{**base,'consent':1},{**base,'excerpt':'tiny'},{**base,'question':'q'*301},{**base,'history':[]},{**base,'mode':'unknown'}):
   with self.assertRaises(ValueError):feature_request('coach',data)
  for origin in ('mock','recall'):
   with self.assertRaises(ValueError):feature_request(origin,base)
 def test_general_question_all_origins(self):
  for origin in labels:
   mode="practice" if origin in ("mock","recall") else "explain"
   data=dict(excerpt="",question="Explain photosynthesis",mode=mode,consent=True)
   self.assertEqual(feature_request(origin,data),("",data["question"],mode))
   with self.assertRaises(ValueError):feature_request(origin,{**data,"consent":False})
 def test_feature_and_timed_denials(self):
  m=ModuleType('accounts.academic_workspace_r141');user=object();seen=[];denied=set()
  def fresh(u,f):
   seen.append(f)
   if f in denied:raise PermissionError()
   return u
  m.fresh_user=fresh
  with patch.dict(sys.modules,{'accounts.academic_workspace_r141':m}),patch('accounts.assessment_guard_r147.active',return_value=False) as active:
   for origin in labels:
    if origin=='free_promo':continue
    seen.clear();self.assertTrue(feature_access(user,origin));self.assertEqual(tuple(seen),generation_features(origin))
    for f in generation_features(origin):
     denied.add(f);self.assertFalse(feature_access(user,origin));denied.clear()
   active.return_value=True
   for origin in labels:
    if origin!='free_promo':self.assertFalse(feature_access(user,origin))
  with patch('cwic.feature_gateway_r158.generation_owner',return_value=user) as grant:
   self.assertTrue(feature_access(user,'free_promo'));grant.assert_called_once_with(user,'free_promo')
   grant.return_value=None;self.assertFalse(feature_access(user,'free_promo'))
 def test_fresh_owner_and_revocation(self):
  current=SimpleNamespace(is_staff=False,is_superuser=False);user=SimpleNamespace(pk=1,is_authenticated=True)
  class User:
   objects=SimpleNamespace(filter=lambda **kw:SimpleNamespace(first=lambda:current))
   pk=1;is_authenticated=True
  modules={n:ModuleType(n) for n in ('accounts.remote_enforcement_m11_r36','accounts.remote_enforcement_rules_r36','accounts.closure_rules_r40','cwic.access056')}
  state={'denied':None,'pending':False,'paid_access':True};modules['accounts.remote_enforcement_m11_r36'].pending_required=lambda u,keys:state['pending'];modules['accounts.remote_enforcement_rules_r36'].ACADEMIC_SWITCHES={};modules['accounts.remote_enforcement_rules_r36'].feature_legal_keys=lambda f:{f};modules['accounts.closure_rules_r40'].feature_allowed=lambda s,f,k:f!=s['denied'];modules['cwic.access056'].decisions=lambda u:state
  with patch.dict(sys.modules,modules),patch('cwic.generation_entitlement_r99.eligible',return_value=True) as eligible,patch('accounts.assessment_guard_r147.active',return_value=False) as active:
   for origin in labels:
    if origin=='free_promo':continue
    self.assertIs(generation_owner(User(),origin),current)
    for f in generation_features(origin):
     state['denied']=f;self.assertIsNone(generation_owner(User(),origin))
    state['denied']=None
   for attr in ('is_staff','is_superuser'):
    setattr(current,attr,True);self.assertIsNone(generation_owner(User(),'coach'));setattr(current,attr,False)
   state['pending']=True;self.assertIsNone(generation_owner(User(),'coach'));state['pending']=False
   active.return_value=True;self.assertIsNone(generation_owner(User(),'coach'));active.return_value=False
   eligible.return_value=False;self.assertIsNone(generation_owner(User(),'coach'))
   eligible.return_value=True;state['paid_access']=False;self.assertIsNone(generation_owner(User(),'coach'))
   tz=ModuleType('django.utils');tz.timezone=SimpleNamespace(now=lambda:object());quota=ModuleType('cwic.ai_quota_m25b');quota.free_promo_runtime_enabled=lambda:True;quota._ordinary_free=lambda u,now:True
   with patch.dict(sys.modules,{'django.utils':tz,'cwic.ai_quota_m25b':quota}):
    self.assertIsNone(generation_owner(User(),'free_promo'))
    state['paid_access']=True;self.assertIsNone(generation_owner(User(),'free_promo'));state['paid_access']=False
    quota.free_promo_runtime_enabled=lambda:False;self.assertIsNone(generation_owner(User(),'free_promo'))
    quota.free_promo_runtime_enabled=lambda:True;quota._ordinary_free=lambda u,now:False;self.assertIsNone(generation_owner(User(),'free_promo'))
 def test_all_feature_surfaces_and_no_alternate_inference(self):
  for filename,origin in [('academic_coach_m02','coach'),('smart_notes_screen','smart_notes'),('focus_study_screen','study_material'),('institutional_questions_m02','mock'),('recall_practice_screen','recall'),('academic_intelligence_m02','exam_rescue')]:self.assertIn("origin:'"+origin+"'",(ROOT/f'mobile/lib/screens/{filename}.dart').read_text())
  for filename in ('academic_assistant_views_r90.py',):self.assertIn('origin=origin',(ROOT/'backend/cwic'/filename).read_text())
  for filename in ('generation_web_r158.py',):self.assertIn('origin=origin',(ROOT/'backend/accounts'/filename).read_text())
  notes=(ROOT/'mobile/lib/screens/campus_ai_r161.dart').read_text();self.assertIn('LessonNotesStorage.save',notes);self.assertIn('beforeWrite:',notes);self.assertIn('FocusStudyScreen(missionId:',notes)
