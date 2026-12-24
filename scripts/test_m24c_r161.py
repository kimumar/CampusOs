"""Portable tests exercise real typed routing and shared chat service with synthetic DB."""
import sys, unittest, uuid
from contextlib import nullcontext, ExitStack
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace, ModuleType
from unittest.mock import patch, Mock
from pathlib import Path
from cwic.chat_router_r161 import route, ROUTES
from cwic.assistant_contract_r136 import Authority, TOOLS
from cwic import chat_service_r161 as service
ROOT=Path(__file__).resolve().parents[1]
class Routing(unittest.TestCase):
 def test_all_routes_are_typed_read_or_preview(self):
  for name,(tool,args,dest) in ROUTES.items():
   self.assertIn(tool,TOOLS); self.assertFalse(TOOLS[tool].confirms);self.assertEqual(dest,None if tool.startswith('finance.') else name)
 def test_routing_and_followup(self):
  self.assertEqual(route('show my courses')['intent'],'courses');self.assertEqual(route('what about next week','timetable')['intent'],'timetable')
  self.assertEqual(route('Find internships for engineering')['args']['query'],'engineering');self.assertNotIn('tool',route('find jobs'))
  self.assertEqual(route('study tomorrow for 120 minutes')['args']['minutes'],120)
  self.assertEqual(route('exam rescue 999 minutes')['args']['minutes'],240)
 def test_basic_calculation_no_model(self):
  self.assertIn('Result: 42',route('calculate 6 * 7')['text']);self.assertIn('undefined',route('4 / 0')['text']);self.assertIn('0.33333333',route('1/3')['text'])
 def test_no_arbitrary_or_financial_actions(self):
  for q in ['transfer money','withdraw','change grades','execute arbitrary SQL']:
   self.assertNotIn('tool',route(q))
  for q,p in [('',None),('x'*301,None),('hello','finance'),('a\x00b',None)]:
   with self.assertRaises(ValueError):route(q,p)
 def test_safe_text_projection(self):
  v=service.display({'kind':'career_results','results':[{'title':'Engineer','secret':'not-visible'}]*20})
  self.assertEqual(v.count('Engineer'),10);self.assertNotIn('secret',v)
  self.assertIn('Nothing will be changed',service.display({'kind':'local_plan_preview','parameters':{'minutes':60}}))
class Turn(unittest.TestCase):
 def setUp(self):
  self.u=SimpleNamespace(pk='u',browser_security_epoch='1');self.auth=Authority('u','1',frozenset({'guidance','courses','gigs','study','cgpa'}));self.paid=True
  m=ModuleType('cwic.access056');m.decisions=lambda u:{'paid_access':self.paid}
  g=ModuleType('cwic.academic_assistant_views_r90');g.run_paid=Mock(return_value={'answer':'A','evidence':'E','practice_question':'','source_sha256':'h'})
  gateway=ModuleType('cwic.feature_gateway_r158');gateway.generation_owner=lambda u,origin:u if self.paid and origin=='chat' else None
  cap=ModuleType('cwic.capacity_m27b');cap.sampled_logical_metric=Mock();cap.current=lambda:(7,{})
  self.g=g;stack=ExitStack();self.addCleanup(stack.close);stack.enter_context(patch.dict(sys.modules,{'cwic.access056':m,'cwic.academic_assistant_views_r90':g,'cwic.feature_gateway_r158':gateway,'cwic.capacity_m27b':cap}));stack.enter_context(patch.object(service,'owner',return_value=self.u));stack.enter_context(patch.object(service,'authority',side_effect=lambda u:self.auth));self.reserve=stack.enter_context(patch.object(service,'reserve',return_value={'remaining':29}));self.read=stack.enter_context(patch.object(service,'deterministic',return_value={'kind':'academic_records','feature':'courses','records':[{'payload':{'code':'ENG101','title':'Engineering','units':3}}]}))
 def ask(self,q,previous=None,authorize=lambda:True):return service.turn(self.u,{'action':'ask','question':q,'previous':previous},authorize,lambda:False,request_id=str(uuid.uuid4()))
 def test_read_no_generation_and_one_quota(self):
  self.assertIn('ENG101',self.ask('my courses')['answer']);self.reserve.assert_called_once();self.g.run_paid.assert_not_called()
 def test_free_career_denied_without_read(self):
  self.paid=False;r=self.ask('engineering jobs');self.assertFalse(r['premium']);self.assertIsNone(r['destination']);self.read.assert_not_called()
 def test_clarification_no_premium_leak(self):
  self.paid=False;r=self.ask('jobs');self.assertIsNone(r['intent']);self.assertFalse(r['premium']);self.read.assert_not_called()
 def test_policy_revoked_during_read(self):
  def revoke(*a,**k):self.auth=Authority('u','2',frozenset());return {'text':'private'}
  self.read.side_effect=revoke
  with self.assertRaises(PermissionError):self.ask('courses')
 def test_account_revoked(self):
  with self.assertRaises(PermissionError):self.ask('courses',authorize=lambda:False)
  self.reserve.assert_not_called()
 def test_generation_consent_and_current_entitlement(self):
  payload={'action':'generate','question':'Explain this','excerpt':'A valid educational passage about energy conservation in physics.','mode':'explain','consent':False}
  with self.assertRaises(ValueError):service.turn(self.u,payload,lambda:True,lambda:True,request_id=str(uuid.uuid4()))
  payload['consent']=True
  with self.assertRaises(PermissionError):service.turn(self.u,payload,lambda:True,lambda:False,request_id=str(uuid.uuid4()))
  self.reserve.assert_not_called();self.g.run_paid.assert_not_called()
  result=service.turn(self.u,payload,lambda:True,lambda:True,request_id=str(uuid.uuid4()));self.assertTrue(result['generated']);self.assertFalse(result['verified']);self.assertEqual(self.g.run_paid.call_args.kwargs['origin'],'chat')
 def test_extra_history_field_denied(self):
  with self.assertRaises(ValueError):service.turn(self.u,{'action':'ask','question':'courses','previous':None,'history':[]},lambda:True,lambda:False,request_id=str(uuid.uuid4()))
  self.reserve.assert_not_called()
 def test_missing_idempotency_key_denied_before_routing_or_quota(self):
  with self.assertRaises(ValueError):service.turn(self.u,{'action':'ask','question':'courses','previous':None},lambda:True,lambda:False)
  self.reserve.assert_not_called();self.read.assert_not_called()
class Usage(unittest.TestCase):
 def test_shared_account_daily_boundary_and_downgrade(self):
  users={i:SimpleNamespace(pk=i) for i in ('a','b')};rows={};paid=[False]
  class CoreQuotaExceeded(ValueError):pass
  def reserve_core(user,request_id=None,payload=None):
   row=rows.setdefault(user.pk,{'used':0,'keys':set()});limit=150 if paid[0] else 30
   if request_id in row['keys']:raise ValueError('replay')
   if row['used']>=limit:raise CoreQuotaExceeded('exhausted')
   row['keys'].add(request_id);row['used']+=1
   return {'remaining':limit-row['used'],'limit':limit,'used':row['used']}
  def core_status(user):
   limit=150 if paid[0] else 30;used=rows.get(user.pk,{}).get('used',0)
   return {'remaining':max(0,limit-used),'limit':limit,'used':used}
  quota=ModuleType('cwic.ai_quota_m25b');quota.reserve_core=reserve_core;quota.core_status=core_status;quota.generation_status=lambda user:{'tier':'plus' if paid[0] else 'free','enabled':False};quota.CoreQuotaExceeded=CoreQuotaExceeded
  rules=ModuleType('cwic.ai_quota_rules_m25b');rules.require_request_id=lambda value:value if isinstance(value,str) and len(value)==36 else (_ for _ in ()).throw(ValueError('idempotency required'))
  with patch.dict(sys.modules,{'cwic.ai_quota_m25b':quota,'cwic.ai_quota_rules_m25b':rules}),patch.object(service,'owner',side_effect=lambda u:u):
   self.assertEqual(service.reserve(users['a'],consume=False)['remaining'],30);self.assertFalse(rows)
   for _ in range(30):service.reserve(users['a'],request_id=str(uuid.uuid4()))
   self.assertEqual(len(rows),1)
   with self.assertRaises(service.ChatLimit):service.reserve(users['a'],request_id=str(uuid.uuid4()))
   self.assertEqual(service.reserve(users['b'],request_id=str(uuid.uuid4()))['remaining'],29)
   paid[0]=True;self.assertEqual(service.reserve(users['a'],request_id=str(uuid.uuid4()))['remaining'],119);paid[0]=False
   with self.assertRaises(service.ChatLimit):service.reserve(users['a'],request_id=str(uuid.uuid4()))
   with self.assertRaises(ValueError):service.reserve(users['b'])
class Wiring(unittest.TestCase):
 def test_shared_routes_and_local_privacy(self):
  def read(p):return (ROOT/p).read_text()
  for p in ['backend/cwic/chat_api_r161.py','backend/accounts/chat_web_r161.py']:self.assertIn('turn(request.user',read(p))
  self.assertIn('cw_student_chat_r161',read('backend/config/urls.py'));self.assertIn('academic/assistant/chat/',read('backend/accounts/urls.py'))
  self.assertIn('confirmAssistantPlan:true',read('mobile/lib/screens/campus_ai_r161.dart'));self.assertIn('CAREER_PLACEHOLDER',read('backend/accounts/static/accounts/chat_ui_r161.js'))
  self.assertIn('campus_chat_encrypted_r161',read('mobile/lib/services/chat_vault_r161.dart'))
if __name__=='__main__':unittest.main()
