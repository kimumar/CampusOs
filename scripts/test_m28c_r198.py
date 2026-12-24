"""Portable tests exercise the actual fresh gate with explicit mocked I/O.
Not ORM, token, inference, or device acceptance.
"""
import unittest
from types import SimpleNamespace, ModuleType
from unittest.mock import patch, Mock
from pathlib import Path
from datetime import timedelta
from cwic.test_entitlement_consumer_inventory_r193 import user, NOW
from cwic.subscription_rules055i import snapshot
from accounts.remote_enforcement_m11_r36 import fresh_content_state
from accounts.closure_rules_r40 import feature_allowed
from accounts.remote_enforcement_rules_r36 import ACADEMIC_SWITCHES
ROOT=Path(__file__).resolve().parents[1]

def projection(u):
    state=snapshot(u,NOW)
    if state['state']!='unverified':state['features']['academics']=True
    state['remote_disabled_features']=[];state['maintenance_mode']=False
    return state

class FreshGate(unittest.TestCase):
    def setUp(self):
        self.caller=SimpleNamespace(pk='own',is_authenticated=True)
        self.current=user(pk='own',is_staff=False,is_superuser=False)
        self.query=Mock();self.query.filter.return_value.first.return_value=self.current
        models=ModuleType('accounts.models');models.StudentUser=SimpleNamespace(objects=self.query)
        access=ModuleType('cwic.access056');self.state=Mock(side_effect=projection);access.decisions=self.state
        self.modules=patch.dict('sys.modules',{'accounts.models':models,'cwic.access056':access});self.modules.start();self.addCleanup(self.modules.stop)
        self.legal=patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False);self.pending=self.legal.start();self.addCleanup(self.legal.stop)
    def test_free_academic_and_denied_plus(self):
        self.assertIsNotNone(fresh_content_state(self.caller,'academics'))
        self.assertIsNone(fresh_content_state(self.caller,'academics',paid=True))
        self.query.filter.assert_called_with(pk='own',is_active=True,email_verified=True)
    def test_paid_sponsored_lifetime_parity(self):
        for grant in ({'paid_until':NOW+timedelta(days=1)},{'sponsored_until':NOW+timedelta(days=1)},{'complimentary_lifetime':True}):
            with self.subTest(grant=grant):
                self.query.filter.return_value.first.return_value=user(pk='own',is_staff=False,is_superuser=False,**grant)
                self.assertIsNotNone(fresh_content_state(self.caller,'academics',paid=True))
                self.assertIsNone(fresh_content_state(self.caller,'academics',paid=False))
    def test_stale_paid_caller_cannot_override(self):
        self.caller.paid_until=NOW+timedelta(days=1)
        self.assertIsNone(fresh_content_state(self.caller,'academics',paid=True))
    def test_expired_and_missing_account(self):
        self.current.paid_until=NOW
        self.assertIsNone(fresh_content_state(self.caller,'academics',paid=True))
        self.query.filter.return_value.first.return_value=None
        self.assertIsNone(fresh_content_state(self.caller,'account',rights=True))
    def test_specific_switch(self):
        state=projection(self.current);state['remote_disabled_features']=['questions'];self.state.side_effect=None;self.state.return_value=state
        self.assertIsNone(fresh_content_state(self.caller,'questions'))
        self.assertIsNotNone(fresh_content_state(self.caller,'courses'))
    def test_maintenance_and_rights(self):
        state=projection(self.current);state['maintenance_mode']=True;self.state.side_effect=None;self.state.return_value=state
        self.assertIsNone(fresh_content_state(self.caller,'academics'))
        self.assertIsNotNone(fresh_content_state(self.caller,'account',rights=True))
        self.assertIsNone(fresh_content_state(self.caller,'academics',rights=True))
    def test_legal_and_rights(self):
        self.pending.return_value=True
        self.assertIsNone(fresh_content_state(self.caller,'study'))
        self.assertIsNotNone(fresh_content_state(self.caller,'account',rights=True))
    def test_staff_and_anonymous(self):
        self.current.is_staff=True
        self.assertIsNone(fresh_content_state(self.caller,'study'))
        self.caller.is_authenticated=False
        self.assertIsNone(fresh_content_state(self.caller,'account',rights=True))
    def test_change_between_entry_and_return(self):
        self.current.complimentary_lifetime=True
        self.assertIsNotNone(fresh_content_state(self.caller,'academics',paid=True))
        self.current.complimentary_lifetime=False
        self.assertIsNone(fresh_content_state(self.caller,'academics',paid=True))

class SourcePaths(unittest.TestCase):
    def test_publication_paths(self):
        for path,needle in [('accounts/dashboard_layout_r86.py',"fresh_content_state(user,'academics',paid=True)"),('accounts/academic_quota_views_m24.py',"paid=result['unlimited']"),('cwic/academic_assistant_views_r90.py','if not authorize():return private'),('cwic/chat_service_r161.py','initial_paid'),('cwic/visual_api_r180.py','if not current():return private'),('cwic/vision_api_r187.py','if not authorize():return respond'),('campus_pulse/views.py',"status=410"),('cwic/connect_preview055.py',"fresh_content_state(request.user,'connect_integration')"),('cwic/insights056.py',"fresh_content_state(request.user,'academics')")]:
            with self.subTest(path=path):self.assertIn(needle,(ROOT/'backend'/path).read_text())
    def test_recovery_rights_not_paid(self):
        for path in ('accounts/cloud_views.py','accounts/academic_sync_r98.py','cwic/privacy_export055.py'):
            self.assertIn('rights=True',(ROOT/'backend'/path).read_text())
    def test_worker_recheck_and_private_cache(self):
        text=(ROOT/'backend/accounts/retention_push_m08.py').read_text()
        self.assertGreaterEqual(text.count('not eligible(user,now)'),3)
        for path in ('accounts/academic_quota_views_m24.py','cwic/academic_assistant_views_r90.py','accounts/dashboard_layout_r86.py','cwic/insights056.py','cwic/privacy_export055.py'):
            self.assertIn('private, no-store',(ROOT/'backend'/path).read_text())
if __name__=='__main__':unittest.main()
