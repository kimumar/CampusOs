"""Portable entitlement policy and isolated real function checks. No ORM acceptance."""
import ast,unittest
from pathlib import Path
from types import SimpleNamespace,ModuleType
from unittest.mock import patch,Mock
from datetime import timedelta
from test_m28c_r198 import FreshGate,projection,user,NOW
from accounts.remote_enforcement_m11_r36 import fresh_content_state
from accounts.remote_enforcement_rules_r36 import route_feature,rights_action
ROOT=Path(__file__).resolve().parents[1]
def isolated(path,name,namespace):
    node=next(n for n in ast.parse((ROOT/path).read_text()).body if isinstance(n,ast.FunctionDef) and n.name==name)
    node.decorator_list=[]
    exec(compile(ast.Module(body=[node],type_ignores=[]),path,'exec'),namespace)
    return namespace[name]
class CommercialGate(FreshGate):
    def test_four_tiers_commercial(self):
        for grant,paid in [({},False),({'paid_until':NOW+timedelta(days=1)},True),({'sponsored_until':NOW+timedelta(days=1)},True),({'complimentary_lifetime':True},True)]:
            self.query.filter.return_value.first.return_value=user(pk='own',is_staff=False,is_superuser=False,**grant)
            for feature in ('gigs','opportunities'):
                self.assertEqual(fresh_content_state(self.caller,feature,paid=True) is not None,paid)
            for feature in ('connect','circles','worklife'):
                self.assertIsNotNone(fresh_content_state(self.caller,feature))
            self.assertEqual(fresh_content_state(self.caller,'connect',paid=False) is not None,not paid)
    def test_downgrade_and_rights(self):
        self.current.complimentary_lifetime=True
        self.assertIsNotNone(fresh_content_state(self.caller,'gigs',paid=True))
        self.current.complimentary_lifetime=False
        self.assertIsNone(fresh_content_state(self.caller,'gigs',paid=True))
        self.pending.return_value=True
        self.assertIsNone(fresh_content_state(self.caller,'connect'))
        self.assertIsNotNone(fresh_content_state(self.caller,'account',rights=True))
    def test_feature_switch_and_maintenance(self):
        self.current.complimentary_lifetime=True
        state=projection(self.current);state['remote_disabled_features']=['opportunities'];state['features']['opportunities']=False;self.state.side_effect=None;self.state.return_value=state
        self.assertIsNone(fresh_content_state(self.caller,'opportunities'))
        self.assertIsNotNone(fresh_content_state(self.caller,'gigs',paid=True))
        state['maintenance_mode']=True
        self.assertIsNone(fresh_content_state(self.caller,'gigs',paid=True))
        self.assertIsNotNone(fresh_content_state(self.caller,'account',rights=True))
class BoundaryTests(unittest.TestCase):
    def test_real_gigs_gate(self):
        fn=isolated('backend/campus_gigs/policy.py','premium_eligible',{})
        with patch('accounts.remote_enforcement_m11_r36.fresh_content_state',side_effect=[{'paid_access':True},None]) as gate:
            self.assertTrue(fn('student'));self.assertFalse(fn('student'))
            gate.assert_called_with('student','gigs',paid=True)
    def test_retired_aggregate_all_periods(self):
        class Result(dict):
            def __init__(self,data,status):super().__init__();self.data=data;self.status=status
        fn=isolated('backend/campus_pulse/views.py','community_pulse',{'JsonResponse':Result})
        for period in ('today','week','month','other'):
            r=fn(None,period);self.assertEqual(r.status,410);self.assertEqual(r.data['code'],'feature_retired');self.assertEqual(r['Cache-Control'],'private, no-store')
        self.assertIsNone(route_feature('/api/v1/auth/community-pulse/week/'))
        self.assertEqual(route_feature('/api/v1/auth/academic-progress/'),'pulse')
    def test_owned_recovery_routes_remain_narrow(self):
        for p in ('/api/v1/gigs/jobs/3/saved/','/api/v1/gigs/jobs/3/application/','/api/v1/cwic/circles/2/membership/'):
            self.assertTrue(rights_action(p,'DELETE'));self.assertFalse(rights_action(p,'GET'))
        self.assertTrue(rights_action('/api/v1/cwic/connect/3/report/','POST'))
    def test_session_tier_pin(self):
        fn=isolated('backend/cwic/collaboration.py','tier_current',{})
        with patch('accounts.remote_enforcement_m11_r36.fresh_content_state',side_effect=[{},None]) as gate:
            self.assertTrue(fn('u',{'limited':True}));gate.assert_called_with('u','circles',paid=False)
            self.assertFalse(fn('u',{'limited':False}));gate.assert_called_with('u','circles',paid=True)
    def test_recruitment_downgrade_after_event_rolls_back(self):
        row=SimpleNamespace(pk=3,payload={'identity':'a','job':4,'terms':{'frequency':2}})
        svc=Mock();svc.rows.return_value=[row]
        events=Mock();events.objects.filter.return_value.count.return_value=0
        tx=Mock();record=Mock();eligible=Mock();eligible.filter.return_value.first.return_value=SimpleNamespace(pk=4)
        allowed=Mock(side_effect=[True,True,False])
        from zoneinfo import ZoneInfo
        fn=isolated('backend/accounts/recruitment_delivery_r74.py','serve',dict(svc=svc,timezone=SimpleNamespace(now=lambda:NOW),ZoneInfo=ZoneInfo,identity=lambda *a:'viewer',premium_eligible=lambda u:True,enabled=lambda:True,DomainEvent=events,SERVED='served',timedelta=timedelta,allowed=allowed,uuid4=lambda:SimpleNamespace(hex='token'),record_event=record,transaction=tx))
        self.assertIsNone(fn('u',eligible));record.assert_called_once();tx.set_rollback.assert_called_once_with(True)
    def test_ad_cta_return_rechecks(self):
        path=ROOT/'backend/accounts/campaign_delivery_r65.py'
        node=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='cta')
        self.assertTrue(any(isinstance(n,ast.If) and 'permitted' in ast.unparse(n.test) for n in node.body))
    def test_indirect_and_publication_wiring(self):
        for p,needles in {
            'backend/cwic/ecosystem055n.py':['permitted={kind:searchable(feature)','fresh_user(user,\'opportunities\')'],
            'backend/cwic/notification053.py':['allowed_kinds','private, no-store'],
            'backend/campus_gigs/application055k.py':['transaction.set_rollback(True)','private, no-store'],
            'backend/campus_gigs/views036.py':['transaction.set_rollback(True)'],
            'backend/accounts/campaign_delivery_r65.py':['fresh_content_state(user,FEATURE[placement],paid=False)','placement==\'pulse\'','transaction.set_rollback(True)'],
            'backend/accounts/subscription_views055i.py':['select_for_update()','fresh_content_state','private, no-store'],
            'backend/cwic/career_assistant_r137.py':['_fresh_user(user,current,spec.feature)'],
        }.items():
            with self.subTest(path=p):
                s=(ROOT/p).read_text();[self.assertIn(n,s) for n in needles]
if __name__=='__main__':unittest.main()
