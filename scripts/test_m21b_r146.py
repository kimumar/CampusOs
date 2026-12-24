import subprocess,unittest,sys
from pathlib import Path
from types import SimpleNamespace,ModuleType
from unittest.mock import patch
from cwic.assistant_contract_r136 import Authority, ContractDenied, deterministic, issue_confirmation
ROOT=Path(__file__).resolve().parents[1]
class Revision(unittest.TestCase):
 def setUp(self):
  self.a=Authority('7','r',frozenset({'recall','academic_coach','exam_rescue'}));self.user=SimpleNamespace(pk=7,is_authenticated=True);self.stub=ModuleType('accounts.revision_web_r146');self.stub.revision_policy=lambda u,s:(u,{'unlimited':False,'history_days':14,'preview_allowed':True});self.urls=ModuleType('django.urls');self.urls.reverse=lambda n,kwargs=None:'/revision/'+(kwargs or {}).get('section','billing')
 def call(self,name,**kw):
  with patch("accounts.assessment_guard_r147.active",return_value=False), patch.dict(sys.modules,{'accounts.revision_web_r146':self.stub,'django.urls':self.urls}):
   return deterministic(name,kw.get('args',{'limit':40}),self.a,kw.get('current',self.a),user=kw.get('user',self.user))
 def test_all_guidance(self):
  for s in ('recall','mastery','mistakes'):
   v=self.call('revision.'+s+'.read');self.assertFalse(v['generated']);self.assertTrue(v['local_only']);self.assertEqual(v['section'],s);self.assertEqual(v['limit'],3);self.assertEqual(v['history_days'],14);self.assertNotIn('records',v);self.assertTrue(v['upgrade_url'])
 def test_plus(self):
  self.stub.revision_policy=lambda u,s:(u,{'unlimited':True,'history_days':None,'preview_allowed':True});v=self.call('revision.mastery.read');self.assertEqual(v['limit'],40);self.assertIsNone(v['upgrade_url'])
 def test_account_authority(self):
  for kw in ({'user':SimpleNamespace(pk=8,is_authenticated=True)},{'current':Authority('7','new',self.a.features)},{'args':{'record':'secret'}},{'args':{'limit':41}},{'current':Authority('7','r',frozenset())}):
   with self.assertRaises(ContractDenied):self.call('revision.mastery.read',**kw)
 def test_revocation(self):
  self.stub.revision_policy=lambda u,s:(_ for _ in ()).throw(PermissionError())
  with self.assertRaises(ContractDenied):self.call('revision.mastery.read')
 def test_no_write_or_exam(self):
  with self.assertRaises(ContractDenied):self.call('revision.answers.read')
  with self.assertRaises(ContractDenied):issue_confirmation('revision.recall.read',{'limit':1},self.a,self.a,secret=b'x'*32,now=1)
 def test_local_browser(self):
  p=subprocess.run(['node',str(ROOT/'scripts/m21b_revision_r146_test.cjs')],capture_output=True,text=True,timeout=45);self.assertEqual(p.returncode,0,p.stdout+p.stderr)
 def test_source_wiring(self):
  s=(ROOT/'backend/accounts/static/accounts/revision_r146.js').read_text();v=(ROOT/'backend/accounts/revision_web_r146.py').read_text();h=(ROOT/'backend/accounts/templates/accounts/revision_r146.html').read_text()
  for x in ('fetch(','XMLHttpRequest','FormData','innerHTML','sendBeacon'):self.assertNotIn(x,s)
  for x in ('navigator.locks.request','localStorage.getItem(store)!==expected','cw-private-invalidated','epoch!==n','Date.now()>=expiry','visibilitychange','article.isConnected','same(effective(r,bank,now),Object.fromEntries','CampusWalkManualBackup/1'):self.assertIn(x,s)
  for x in ('@student_route','@require_GET',"fresh_user(owner, 'recall')",'paid_access','insight_history_days','salted_hmac'):self.assertIn(x,v)
  self.assertNotIn('<form',h);self.assertIn('cw_billing',h);self.assertIn('How to use',h)
  self.assertIn('cw_student_revision_r146',(ROOT/'backend/config/urls.py').read_text());self.assertIn('revision_r146.html',(ROOT/'backend/accounts/templates/accounts/student_web_r133.html').read_text());self.assertIn('cw_student_revision_r146',(ROOT/'backend/accounts/templates/accounts/academic_workspace_r141.html').read_text())
