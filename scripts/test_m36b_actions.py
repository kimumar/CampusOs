import unittest,sys,uuid
from datetime import datetime,timezone
from types import ModuleType,SimpleNamespace
from unittest.mock import Mock,patch
from contextlib import nullcontext
from cwic.action_rules_m36b import command
from cwic.chat_router_r161 import route
from cwic.assistant_contract_r136 import Authority,ContractDenied
from cwic import academic_actions_m36b as actions,chat_service_r161 as service
from scripts.test_m24c_r161 import Turn as BaseTurn

class Grammar(unittest.TestCase):
 def test_complete(self):self.assertEqual(command('Please mark my task Mechanics as done.'),{'kind':'task_complete','title':'Mechanics'})
 def test_deadline(self):self.assertEqual(command('reschedule my task Mechanics to 2026-12-15T10:00+01:00')['due_at'],'2026-12-15T10:00:00+01:00')
 def test_lecture(self):self.assertEqual(command('Move PHY 101 lecture on Monday to Tuesday 10:00-11:00'),dict(kind='lecture_move',code='PHY101',old_day=1,day=2,start_minute=600,end_minute=660))
 def test_bad_dates_and_clocks(self):
  for q in ['reschedule my task A to 2026-02-30T10:00Z','reschedule my task A to 2026-12-15T10:00','move PHY101 lecture on Monday to Tuesday 25:00-26:00','move PHY101 lecture on Monday to Tuesday 10:00-09:00','move PHY101 lecture on Monday to Tuesday 23:00-24:01']:
   self.assertIsNone(command(q));self.assertFalse(route(q).get('academic_generation'))
 def test_notes_and_recall(self):
  self.assertEqual(command('find energy in my smart notes'),dict(kind='notes_find',query='energy'));self.assertEqual(command('recall energy from my study history'),dict(kind='recall_find',query='energy'))
 def test_other_account_and_arbitrary(self):
  for q in ['delete my records','change my grades','execute arbitrary SQL','mark another student task A complete']:
   self.assertNotIn('typed_action',route(q));self.assertNotIn('tool',route(q))
 def test_session_scope(self):
  a=Authority('u','1',frozenset({'planner'}));self.assertNotEqual(actions._scope(a,'a'*64),actions._scope(a,'b'*64))
  with self.assertRaises(ContractDenied):actions._scope(a,'short')

class TurnTests(BaseTurn):
 def test_local_mutation_preview_no_model(self):
  self.auth=Authority('u','1',frozenset({'guidance','planner','study'}));r=self.ask('mark my task Mechanics complete');self.assertEqual(r['local_action'],dict(kind='task_complete',title='Mechanics'));self.assertFalse(r['generated']);self.reserve.assert_called_once();self.read.assert_not_called();self.g.run_paid.assert_not_called()
 def test_denied_feature_no_descriptor(self):
  r=self.ask('mark my task Mechanics complete');self.assertNotIn('local_action',r);self.g.run_paid.assert_not_called()
 def test_lookup_no_model(self):
  self.auth=Authority('u','1',frozenset({'guidance','smart_notes','recall','study'}));r=self.ask('find energy in my notes');self.assertEqual(r['destination'],'notes');self.assertEqual(r['local_action']['query'],'energy');self.g.run_paid.assert_not_called()
 def test_client_cannot_apply(self):
  with self.assertRaises(ValueError):service.turn(self.u,{'action':'confirm_action','kind':'task','token':'fake','confirmed':True},lambda:True,lambda:False,request_id=str(uuid.uuid4()))
  self.reserve.assert_not_called()
 def test_browser_preview_uses_server_scope(self):
  self.auth=Authority('u','1',frozenset({'guidance','planner','study'}));prepared={'confirmation':{'kind':'task','token':'signed','summary':'Review'}}
  with patch.object(actions,'prepare',return_value=prepared) as p:
   r=service.turn(self.u,{'action':'ask','question':'mark my task Mechanics done','previous':None},lambda:True,lambda:False,request_id=str(uuid.uuid4()),action_scope='a'*64)
  self.assertEqual(p.call_args.args[-1],'a'*64);self.assertEqual(r['confirmation'],prepared['confirmation']);self.g.run_paid.assert_not_called()

class Confirm(unittest.TestCase):
 def setUp(self):
  self.u=SimpleNamespace(pk='u');self.a=Authority('u','1',frozenset({'planner','study'}));self.applied=Mock(return_value={'revision':2});m=ModuleType('accounts.academic_workspace_r141');m.apply=self.applied;d=ModuleType('django.db');d.transaction=SimpleNamespace(atomic=nullcontext)
  for p in [patch.dict(sys.modules,{'accounts.academic_workspace_r141':m,'django.db':d}),patch.object(service,'owner',return_value=self.u),patch.object(service,'authority',side_effect=lambda u:self.a)]:p.start();self.addCleanup(p.stop)
  self.data=dict(action='confirm_action',kind='task',token='signed',confirmed=True)
 def execute(self,d=None,auth=lambda:True):return actions.execute(self.u,self.data if d is None else d,auth,'a'*64)
 def test_no_confirm_or_arbitrary_payload(self):
  for d in [{**self.data,'confirmed':False},{**self.data,'kind':'course'},{**self.data,'extra':'x'},{**self.data,'confirmed':1}]:
   with self.assertRaises(ContractDenied):self.execute(d)
  self.applied.assert_not_called()
 def test_permission_denied(self):
  with self.assertRaises(PermissionError):self.execute(auth=lambda:False)
  self.applied.assert_not_called()
 def test_bound_apply(self):
  self.assertTrue(self.execute()['saved']);self.applied.assert_called_once_with(self.u,'task','signed',actions._scope(self.a,'a'*64))
 def test_conflict_not_retried(self):
  self.applied.side_effect=ValueError('conflict')
  with self.assertRaises(ValueError):self.execute()
  self.applied.assert_called_once()
 def test_recheck_after_apply(self):
  def revoke(*a):self.a=Authority('u','2',frozenset());return {'revision':2}
  self.applied.side_effect=revoke
  with self.assertRaises(PermissionError):self.execute()
 def test_replay_rejected_by_shared_cas(self):
  self.applied.side_effect=[{'revision':2},ValueError('replayed')];self.assertTrue(self.execute()['saved'])
  with self.assertRaises(ValueError):self.execute()

# Do not rediscover imported base test classes.
del BaseTurn
