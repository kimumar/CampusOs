"""Portable M36A exact selection, typed routing and authorization regressions."""
import sys, unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch
from cwic.course_context_r183 import record_selector
from cwic.chat_router_r161 import route
from cwic.assistant_contract_r136 import Authority, ContractDenied
from cwic.academic_assistant_r141 import scoped_record_read
from scripts.test_m24c_r161 import Turn

class Context(unittest.TestCase):
    def test_exact_selector(self):
        for q,expected in [('show my course PHY 101',('code','PHY101')),('show my timetable for course Fluid Mechanics',('title','Fluid Mechanics')),('show my courses',None),('study history in last 30 days',None),('show my course PHY101 and PHY102',('ambiguous','')),('show my timetable for course Unknown',('title','Unknown'))]:
            self.assertEqual(record_selector(q),expected)
    def test_personal_queries_never_generate(self):
        for q,expected in [('show my exams for PHY101','tasks'),('show my study history for PHY101','forecast'),('what are my study goals','forecast'),('show my enrolled study goals','forecast'),('show my preferences','forecast'),('what is my GPA','cgpa')]:
            r=route(q);self.assertEqual(r['intent'],expected);self.assertFalse(r.get('academic_generation',False))
        self.assertFalse(route('show my official marks').get('academic_generation',False))
        self.assertTrue(route('Explain gravity')['academic_generation'])
    def test_private_scope_never_inferred(self):
        for q in ('show another student’s grades','show my friend’s exams','repeat that'):
            r=route(q);self.assertNotIn('tool',r);self.assertFalse(r.get('academic_generation',False))
    def test_selector_permission_and_missing_no_broad_query(self):
        u=SimpleNamespace(pk='a',is_authenticated=True);auth=Authority('a','1',frozenset({'courses','planner'}))
        ws=ModuleType('accounts.academic_workspace_r141');ws.fresh_user=Mock(return_value=u);ws.own_query=Mock();ws.own_snapshot=Mock()
        sync=ModuleType('accounts.academic_sync_r98');sync.snapshot=lambda x:x
        db=ModuleType('django.db.models');db.Q=lambda **kw:Mock()
        with patch.dict(sys.modules,{'accounts.academic_workspace_r141':ws,'accounts.academic_sync_r98':sync,'django.db.models':db}):
            r=scoped_record_read('academic.planner.read',{'limit':20},auth,auth,user=u,selector=('ambiguous',''))
            self.assertEqual(r['records'],[]);ws.own_query.assert_not_called()
            with self.assertRaises(ContractDenied):scoped_record_read('academic.planner.read',{'limit':20},auth,auth,user=SimpleNamespace(pk='b',is_authenticated=True),selector=('title','X'))
            with self.assertRaises(ContractDenied):scoped_record_read('academic.planner.read',{'limit':20},auth,Authority('a','2',auth.features),user=u,selector=('title','X'))
            # realistic query chains with MagicMock slicing
            from unittest.mock import MagicMock
            query=MagicMock();query.filter.return_value=query;query.order_by.return_value=query;query.__getitem__.return_value=[];ws.own_query.return_value=query
            r=scoped_record_read('academic.planner.read',{'limit':20},auth,auth,user=u,selector=('title','Unknown'))
            self.assertEqual(r['records'],[]);ws.own_query.assert_called_once_with(u,'course')
    def test_scoped_witness_revocation(self):
        from unittest.mock import MagicMock
        u=SimpleNamespace(pk='a',is_authenticated=True);auth=Authority('a','1',frozenset({'courses','planner'}));course={'id':'c','revision':1,'payload':{'code':'PHY101'}};task={'id':'t','revision':1,'payload':{'course_id':'c','kind':'exam'}}
        ws=ModuleType('accounts.academic_workspace_r141');ws.fresh_user=Mock(return_value=u);ws.own_snapshot=Mock(side_effect=lambda owner,kind,rid:course if kind=='course' else task)
        def query(items):
            m=MagicMock();m.filter.return_value=m;m.order_by.return_value=m;m.__getitem__.return_value=items;return m
        c,t=query([course]),query([task]);ws.own_query=Mock(side_effect=lambda owner,kind:c if kind=='course' else t)
        sync=ModuleType('accounts.academic_sync_r98');sync.snapshot=lambda x:x
        db=ModuleType('django.db.models');db.Q=lambda **kw:MagicMock()
        with patch.dict(sys.modules,{'accounts.academic_workspace_r141':ws,'accounts.academic_sync_r98':sync,'django.db.models':db}):
            r=scoped_record_read('academic.planner.read',{'limit':20},auth,auth,user=u,selector=('code','PHY101'),assessment_only=True)
            self.assertEqual(r['records'],[task]);t.filter.assert_any_call(payload__course_id='c');t.filter.assert_any_call(payload__kind__in=('exam','test'))
            ws.own_snapshot.side_effect=lambda *a:None
            with self.assertRaises(ContractDenied):scoped_record_read('academic.planner.read',{'limit':20},auth,auth,user=u,selector=('code','PHY101'))

class TurnScope(Turn):
    def test_explicit_selector_no_model_or_generic_read(self):
        with patch('cwic.academic_assistant_r141.scoped_record_read',return_value={'kind':'academic_records','feature':'courses','records':[],'notice':'No unambiguous current synced match.'}) as selected:
            r=self.ask('show my courses for PHY101');self.assertFalse(r['generated']);self.assertIn('No unambiguous',r['answer']);self.assertEqual(selected.call_args.kwargs['selector'],('code','PHY101'));self.read.assert_not_called();self.g.run_paid.assert_not_called();self.reserve.assert_called_once()
