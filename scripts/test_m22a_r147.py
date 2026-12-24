import unittest,sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import ModuleType,SimpleNamespace
from unittest.mock import patch,Mock
from accounts.assessment_rules_r147 import number,selection,form_answers,active_deadline
from accounts.championship_rules_r101 import bank,attempt_mapping,private_presentation,canonical_answers,score,deadline,submission_retry
from cwic.assistant_contract_r136 import Authority,ContractDenied,deterministic
ROOT=Path(__file__).resolve().parents[1]
class Form:
 def __init__(self,**data):self.data=data
 def lists(self):return self.data.items()
class Assessment(unittest.TestCase):
 def setUp(self):
  self.now=datetime(2026,12,11,tzinfo=timezone.utc)
  self.q=[{'id':'one','prompt':'Question one','options':['A','B','C','D'],'correct':1,'points':4},{'id':'two','prompt':'Question two','options':['1','2','3','4'],'correct':3,'points':6}]
 def test_bounded_ids(self):
  self.assertEqual(number('9223372036854775807'),2**63-1)
  for value in ('-1','01','1.5','9223372036854775808',' 1','1e1',True,None):
   with self.assertRaises(ValueError):number(value)
 def test_practice_selection(self):
  self.assertEqual(selection('sample',10),3);self.assertEqual(selection('sample',2),2);self.assertEqual(selection('mock',10),10)
  for args in [('exam',3),('sample',11),('practice',0),('practice',True)]:
   with self.assertRaises(ValueError):selection(*args)
 def test_form(self):
  self.assertEqual(form_answers(Form(answer_7=['0'],answer_8=[''],action=['score']),[7,8]),{'7':0})
  self.assertEqual(form_answers(Form(answer_opaque=['123']),['opaque'],timed=True),{'opaque':123})
 def test_form_tamper(self):
  for form in (Form(answer_7=['1','2']),Form(answer_8=['1']),Form(answer_7=['4']),Form(score=['100']),Form(deadline=['2100']),Form(action=['score','start'])):
   with self.assertRaises(ValueError):form_answers(form,[7])
 def test_timed_boundary(self):
  end=self.now+timedelta(minutes=15);self.assertTrue(active_deadline(self.now,end,self.now));self.assertTrue(active_deadline(self.now,end,end-timedelta(microseconds=1)));self.assertFalse(active_deadline(self.now,end,end));self.assertFalse(active_deadline(self.now,end,self.now-timedelta(seconds=1)))
  with self.assertRaises(ValueError):active_deadline(self.now,self.now,self.now)
  self.assertEqual(deadline(self.now,end,3600),end)
 def test_question_bank_validation(self):
  self.assertEqual(bank(self.q,900,24,0,{'kind':'general_knowledge','maximum':10,'mode':'individual','minimum':1})['questions'],self.q)
  with self.assertRaises(ValueError):bank(self.q,59,24,0,{'kind':'general_knowledge','maximum':10,'mode':'individual','minimum':1})
 def test_opaque_attempts(self):
  a=attempt_mapping(self.q);b=attempt_mapping(self.q)
  presented=private_presentation(self.q,'nonce',a)
  self.assertTrue(set(x['id'] for x in presented).isdisjoint(y['id'] for y in b.values()))
  for q in presented:self.assertEqual(set(q),{'id','prompt','options','points'});self.assertTrue(all(set(o)=={'id','text'} for o in q['options']))
  answers={a[q['id']]['id']:a[q['id']]['options'][q['correct']] for q in self.q};self.assertEqual(score(self.q,canonical_answers(self.q,answers,a)),10)
  with self.assertRaises(ValueError):canonical_answers(self.q,answers,b)
  self.assertEqual(score(self.q,{}),0)
 def test_retry(self):
  end=self.now+timedelta(seconds=60);at=self.now+timedelta(seconds=30);prior=dict(attempt=1,plan=2,identity='a',answers={'one':1},points=4)
  args=dict(attempt=1,plan=2,identity='a',answers={'one':1},points=4,started=self.now,submitted=at,deadline=end,recorded=at)
  self.assertTrue(submission_retry(prior,**args))
  for change in ({'answers':{}},{'identity':'b'},{'submitted':end}):
   with self.assertRaises(ValueError):submission_retry(prior,**{**args,**change})
 def test_guard_real_projection(self):
  from accounts.assessment_guard_r147 import active,require_inactive
  tz=ModuleType('django.utils.timezone');tz.now=lambda:self.now
  dp=ModuleType('django.utils.dateparse');dp.parse_datetime=datetime.fromisoformat
  utils=ModuleType('django.utils');utils.timezone=tz
  models=ModuleType('cwic.models');svc=ModuleType('accounts.campaigns_r64');svc.PREFIX='p.'
  # Simple bounded query stand-in; real parser/guard executes.
  class Rows:
   def __init__(self,rows):self.rows=rows
   def order_by(self,*a):return self
   def __getitem__(self,k):return self.rows[k]
  manager=Mock();models.DomainEvent=SimpleNamespace(objects=manager)
  user=SimpleNamespace(pk=7)
  row=SimpleNamespace(payload={'started_at':self.now.isoformat(),'deadline':(self.now+timedelta(minutes=1)).isoformat()})
  with patch.dict(sys.modules,{'django.utils':utils,'django.utils.timezone':tz,'django.utils.dateparse':dp,'cwic.models':models,'accounts.campaigns_r64':svc}):
   manager.filter.return_value=Rows([row]);self.assertTrue(active(user,self.now));self.assertEqual(manager.filter.call_args.kwargs['payload__entrant'],'7')
   with self.assertRaises(PermissionError):require_inactive(user,self.now)
   self.assertFalse(active(user,self.now+timedelta(minutes=1)))
   manager.filter.return_value=Rows([]);self.assertFalse(active(user,self.now))
   manager.filter.return_value=Rows([SimpleNamespace(payload={})]);self.assertTrue(active(user,self.now))
 def test_assistant_bounded_and_guard(self):
  auth=Authority('7','r',frozenset({'questions'}));u=SimpleNamespace(pk=7,is_authenticated=True)
  bankmod=ModuleType('accounts.question_catalogue_m02');bankmod.page=Mock(return_value=({'questions':[{'question':'Q','options':['A','B','C','D'],'topic':'T','course_code':'C','correct_index':1,'explanation':'hidden'}]},[]))
  urls=ModuleType('django.urls');urls.reverse=lambda n:'/practice/'
  with patch.dict(sys.modules,{'accounts.question_catalogue_m02':bankmod,'django.urls':urls}),patch('accounts.assessment_guard_r147.active',return_value=False):
   out=deterministic('assessment.sample.read',{'limit':3},auth,auth,user=u);self.assertEqual(set(out['questions'][0]),{'question','options','topic','course_code'});self.assertFalse(out['generated']);bankmod.page.assert_called_once_with(u,limit=3,mode='sample')
   for n in (0,4,True):
    with self.assertRaises(ContractDenied):deterministic('assessment.sample.read',{'limit':n},auth,auth,user=u)
   with self.assertRaises(ContractDenied):deterministic('assessment.sample.read',{'limit':1},auth,auth,user=SimpleNamespace(pk=8,is_authenticated=True))
  with patch('accounts.assessment_guard_r147.active',return_value=True):
   with self.assertRaises(ContractDenied):deterministic('assessment.sample.read',{'limit':1},auth,auth,user=u)
 def test_wiring(self):
  def read(p):return (ROOT/p).read_text()
  web=read('backend/accounts/assessment_web_r147.py');bank=read('backend/accounts/question_catalogue_m02.py');html=read('backend/accounts/templates/accounts/assessment_r147.html');js=read('backend/accounts/static/accounts/assessment_r147.js')
  for needle in ('timed.start(user,cid,integrity.client_binding(request))','timed.submit(user,cid','_marker_valid(request)','_form_marker(request)','signing.loads','bank.score_shared','form_answers'):self.assertIn(needle,web)
  for needle in ('require_inactive(user)','select_for_update()','fingerprint([rows[pk] for pk in ids])',"consume(user,'past_questions'", "consume(user,'mock'"):self.assertIn(needle,bank)
  self.assertNotIn('request.session.session_key',web);self.assertNotIn('fetch(',js);self.assertNotIn('localStorage',js);self.assertIn('cw-private-invalidated',js);self.assertIn('{% csrf_token %}',html)
  self.assertIn('active(current)',read('backend/cwic/feature_gateway_r158.py'));self.assertIn('generation_owner(request.user,origin)',read('backend/cwic/academic_assistant_views_r90.py'))
  routes=read('backend/config/urls.py');self.assertLess(routes.index('app/academic/practice/'),routes.index('app/academic/<str:kind>/'))
