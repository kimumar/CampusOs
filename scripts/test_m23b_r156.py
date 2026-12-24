"""Portable executable contracts. Native Django/browser/Flutter acceptance is separate."""
import importlib.util,json,sys,unittest,uuid
from pathlib import Path
from types import ModuleType,SimpleNamespace
from unittest.mock import patch,Mock
from cwic.assistant_contract_r136 import Authority,ContractDenied,deterministic
ROOT=Path(__file__).resolve().parents[1]
class Response:
 def __init__(self,data,status=200):self.data=data;self.status_code=status
class BadSignature(ValueError):pass
class QuotaExceeded(ValueError):pass
class POST(dict):
 def getlist(self,k):return [self[k]]
class Planning(unittest.TestCase):
 def setUp(self):
  self.u=SimpleNamespace(pk=7,is_authenticated=True,browser_security_epoch=1)
  self.info={'account':'7','epoch':'1','paid':False,'witness':'current','modes':['mission','assistant','rescue','quick','tomorrow','catch_up'],'task':[],'lecture':[],'course':[]}
  self.tokens={};self.consume=Mock();self.auth=Authority('7','rev',frozenset({'study','academic_coach','exam_rescue'}))
  def loads(t,**kwargs):
   if kwargs.get('max_age')!=300 or t not in self.tokens:raise BadSignature()
   return self.tokens[t]
  def dumps(v,**kwargs):
   t=str(uuid.uuid4());self.tokens[t]=v;return t
  self.context=Mock(return_value=(self.u,self.info));self.stubs={}
  def mod(name,**attrs):
   m=ModuleType(name);m.__dict__.update(attrs);self.stubs[name]=m;return m
  signing=mod('django.core.signing',BadSignature=BadSignature,dumps=dumps,loads=loads)
  mod('django.core',signing=signing);mod('django.http',JsonResponse=Response,HttpResponseForbidden=lambda v:Response(v,403))
  mod('django.views.decorators.csrf',csrf_protect=lambda f:f);mod('django.views.decorators.http',require_http_methods=lambda x:lambda f:f)
  mod('accounts.student_web_r133',student_route=lambda f:f,_render=lambda *a,**kw:Response(kw),_form_marker=lambda r:r.marker,_marker_valid=lambda r:r.POST.get('account_marker')==r.marker)
  mod('accounts.academic_workspace_r141',fresh_user=lambda u,f:u,own_query=lambda u,k:None)
  mod('accounts.academic_sync_r98',snapshot=lambda r:r)
  mod('accounts.assessment_guard_r147',require_protected_inactive=lambda u:None,active=lambda u:False)
  mod('accounts.academic_quota_m24',consume=self.consume,current=lambda:(1,{}),QuotaExceeded=QuotaExceeded)
  mod('accounts.remote_enforcement_m11_r36',permits_feature_content=lambda u,f:True);mod('cwic.access056',decisions=lambda u:{'paid_access':False})
  spec=importlib.util.spec_from_file_location('accounts.planning_web_r156',ROOT/'backend/accounts/planning_web_r156.py');self.web=importlib.util.module_from_spec(spec)
  self.stubs[spec.name]=self.web
  with patch.dict(sys.modules,self.stubs):spec.loader.exec_module(self.web)
  self.web.context=self.context
 def request(self,phase='preview',mode='assistant',**kwargs):
  data=POST(csrfmiddlewaretoken='csrf',account_marker='session',phase=phase,mode=mode,operation=str(uuid.uuid4()),witness='current');data.update(kwargs)
  return SimpleNamespace(user=self.u,method='POST',POST=data,marker='session')
 def test_shared_allowance_and_signed_confirmation(self):
  req=self.request();r=self.web.workspace(req);self.assertEqual(r.status_code,200);self.consume.assert_called_once_with(self.u,'autopilot',{'local_operation':req.POST['operation']},required_feature='academic_coach');req.POST.update(phase='confirm',token=r.data['token']);self.assertTrue(self.web.workspace(req).data['confirmed']);self.assertEqual(self.consume.call_count,1)
 def test_free_quota_denied_and_mission_ordinary(self):
  self.consume.side_effect=QuotaExceeded('limit');self.assertEqual(self.web.workspace(self.request()).status_code,429);self.assertEqual(self.web.workspace(self.request(mode='mission')).status_code,200);self.assertEqual(self.consume.call_count,1)
 def test_stale_account_session_mode_and_private_upload(self):
  req=self.request();r=self.web.workspace(req);req.POST.update(phase='confirm',token=r.data['token']);req.marker='different';req.POST['account_marker']='different';self.assertEqual(self.web.workspace(req).status_code,403)
  self.assertEqual(self.web.workspace(self.request(witness='old')).status_code,409);self.assertEqual(self.web.workspace(self.request(mode='invalid')).status_code,403);self.assertEqual(self.web.workspace(self.request(topics='private')).status_code,400);self.assertEqual(self.web.workspace(self.request(account_marker='wrong')).status_code,403)
 def test_expiry_invalid_token_and_policy_change(self):
  self.assertEqual(self.web.workspace(self.request(phase='confirm',token='expired')).status_code,403)
  self.context.side_effect=[(self.u,self.info),(self.u,{**self.info,'witness':'changed'})];self.assertEqual(self.web.workspace(self.request()).status_code,409)
 def test_protected_mode_denies_before_quota(self):
  self.context.side_effect=PermissionError();self.assertEqual(self.web.workspace(self.request()).status_code,403);self.consume.assert_not_called()
 def test_typed_local_routes(self):
  with patch.dict(sys.modules,self.stubs):
   for mode in self.info['modes']:
    v=deterministic('study.plan.mode.preview',{'mode':mode,'minutes':90},self.auth,self.auth,user=self.u);self.assertEqual(v['parameters']['mode'],mode);self.assertTrue(v['confirmation_required']);self.assertFalse(v['generated'])
   with self.assertRaises(ContractDenied):deterministic('study.plan.mode.preview',{'mode':'unapproved','minutes':90},self.auth,self.auth,user=self.u)
   with self.assertRaises(ContractDenied):deterministic('study.plan.preview',{'minutes':90},self.auth,Authority('7','changed',self.auth.features),user=self.u)
   with self.assertRaises(ContractDenied):deterministic('study.plan.preview',{'minutes':90},self.auth,self.auth,user=SimpleNamespace(pk=8,is_authenticated=True))
   self.stubs['accounts.assessment_guard_r147'].active=lambda u:True
   with self.assertRaises(ContractDenied):deterministic('study.plan.preview',{'minutes':90},self.auth,self.auth,user=self.u)
  self.consume.assert_not_called()
 def test_wiring(self):
  js=(ROOT/'backend/accounts/static/accounts/planning_ui_r156.js').read_text();self.assertIn('AES-GCM',js);self.assertIn('navigator.locks.request',js);self.assertIn('localStorage.getItem(store)!==raw',js);self.assertIn('cwCheckStudyAccessR155',js);self.assertIn("request('confirm'",js);self.assertNotIn('setInterval(refresh',js);self.assertNotIn('JSON.stringify(state)',js);self.assertIn('cw_student_planning_r156',(ROOT/'backend/config/urls.py').read_text())
