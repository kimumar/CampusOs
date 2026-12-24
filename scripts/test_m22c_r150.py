import subprocess,sys,unittest
from pathlib import Path
from types import ModuleType,SimpleNamespace
from unittest.mock import patch
from cwic.assistant_contract_r136 import Authority,ContractDenied,deterministic
ROOT=Path(__file__).resolve().parents[1]
class Forecast(unittest.TestCase):
 def setUp(self):
  self.a=Authority('7','r',frozenset({'academic_report','academic_coach'}));self.user=SimpleNamespace(pk=7,is_authenticated=True);self.stub=ModuleType('accounts.revision_web_r146');self.stub.forecast_policy=lambda u:(u,{'unlimited':False,'history_days':14,'preview_allowed':True});self.urls=ModuleType('django.urls');self.urls.reverse=lambda n,kwargs=None:'/revision/'+(kwargs or {}).get('section','billing')
 def call(self,name='forecast.activity.read',**kw):
  with patch('accounts.assessment_guard_r147.active',return_value=kw.get('active',False)),patch.dict(sys.modules,{'accounts.revision_web_r146':self.stub,'django.urls':self.urls}):
   return deterministic(name,kw.get('args',{}),self.a,kw.get('current',self.a),user=kw.get('user',self.user))
 def test_free_and_paid(self):
  for name in ('forecast.activity.read','forecast.retention.read'):
   v=self.call(name);self.assertFalse(v['generated']);self.assertTrue(v['local_only']);self.assertEqual(v['history_days'],14);self.assertNotIn('forecast_minutes',v);self.assertTrue(v['upgrade_url'])
  self.stub.forecast_policy=lambda u:(u,{'unlimited':True,'history_days':None,'preview_allowed':True});v=self.call();self.assertIsNone(v['history_days']);self.assertIsNone(v['upgrade_url'])
 def test_denials(self):
  for kw in ({'user':SimpleNamespace(pk=8,is_authenticated=True)},{'current':Authority('7','new',self.a.features)},{'args':{'minutes':999}},{'current':Authority('7','r',frozenset())},{'active':True}):
   with self.assertRaises(ContractDenied):self.call(**kw)
  self.stub.forecast_policy=lambda u:(_ for _ in ()).throw(PermissionError())
  with self.assertRaises(ContractDenied):self.call()
 def test_local_algorithm(self):
  p=subprocess.run(['node',str(ROOT/'scripts/m22c_forecast_r150_test.cjs')],capture_output=True,text=True,timeout=45);self.assertEqual(p.returncode,0,p.stdout+p.stderr)
 def test_wiring_and_no_private_network(self):
  web=(ROOT/'backend/accounts/revision_web_r146.py').read_text();js=(ROOT/'backend/accounts/static/accounts/forecast_r150.js').read_text();rev=(ROOT/'backend/accounts/static/accounts/revision_r146.js').read_text();html=(ROOT/'backend/accounts/templates/accounts/revision_r146.html').read_text()
  for v in ('require_inactive(owner)',"fresh_user(owner, 'academic_report')",'JsonResponse','forecast_policy'):
   self.assertIn(v,web)
  self.assertEqual(js.count('root.fetch('),1);self.assertIn("method:'GET'",js);self.assertNotIn('body:',js);self.assertNotIn('fetch(',rev);self.assertIn('policy=await f.authorize(owner);guard(n)',rev);self.assertIn('forecast-output',html);self.assertIn('forecast-course',html)
