import unittest,sys
from pathlib import Path
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from cwic.subscription_rules055i import snapshot
from accounts.academic_quota_rules_m24 import offline_report_state,window,permits
from cwic.signing import issue,verify
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

class M9Tests(unittest.TestCase):
    now=datetime(2026,12,10,tzinfo=timezone.utc)
    def user(self,**kw):
        return SimpleNamespace(**(dict(is_authenticated=True,is_active=True,email_verified=True,complimentary_lifetime=False,paid_until=None,complimentary_until=None,trial_expires_at=None,trial_started_at=None,trial_duration_days=3)|kw))
    def test_trial_does_not_extend_premium(self):
        paid=self.now+timedelta(hours=1);trial=self.now+timedelta(days=2)
        u=self.user(paid_until=paid,trial_expires_at=trial)
        a=snapshot(u,self.now)
        self.assertEqual(a['paid_expires_at'],paid);self.assertEqual(a['expires_at'],trial)
        self.assertFalse(snapshot(u,paid)['paid_access']);self.assertTrue(snapshot(u,paid)['academic_access'])
    def test_sponsored_paid_lifetime_parity(self):
        end=self.now+timedelta(hours=1)
        paid=snapshot(self.user(paid_until=end),self.now)
        sponsored=snapshot(self.user(sponsored_until=end),self.now)
        life=snapshot(self.user(complimentary_lifetime=True),self.now)
        self.assertEqual(paid['features'],sponsored['features']);self.assertEqual(paid['features'],life['features'])
        self.assertEqual(sponsored['paid_expires_at'],end);self.assertTrue(life['lifetime']);self.assertIsNone(life['paid_expires_at'])
    def test_unverified_lifetime_denied(self):
        a=snapshot(self.user(complimentary_lifetime=True,email_verified=False),self.now)
        self.assertFalse(a['paid_access']);self.assertIsNone(a['paid_expires_at'])
    def test_report_monotonic_and_conflicts(self):
        for reported in (0,1,2,3,4,5,6):
            value,blocked=offline_report_state(5,2,reported)
            self.assertEqual(blocked,reported<2 or reported>5)
            self.assertEqual(value,2 if blocked else reported)
        self.assertEqual(offline_report_state(None,None,2),(None,True))
        for invalid in (-1,101,True,'2'):
            with self.assertRaises(ValueError):offline_report_state(5,2,invalid)
    def test_lagos_boundary_and_prepaid_cap(self):
        t=datetime(2026,12,13,22,59,59,tzinfo=timezone.utc)
        self.assertNotEqual(window('autopilot',t)[0],window('autopilot',t+timedelta(seconds=1))[0])
        self.assertTrue(permits(5,2,3));self.assertFalse(permits(5,3,3))
    def test_signed_policy_scope_expiry_and_device(self):
        k=Ed25519PrivateKey.generate();end=self.now+timedelta(hours=1)
        token=issue(k,account='a',device_key_id='d',key_id='key',now=self.now,paid_until=end,scope=['quota:ocr','quota-policy:4','quota-id:abc','quota-units:2','quota-window:2026-12-07'],entitlement_version=3,hours=24)
        args=dict(public_keys={'key':k.public_key()},account='a',device_key_id='d',now=self.now,minimum_version=3,required_scope='quota:ocr')
        self.assertIn('quota-policy:4',verify(token,**args)['scope'])
        for change in ({'device_key_id':'other'},{'minimum_version':4},{'now':end},{'account':'other'},{'required_scope':'quota:mock'}):
            with self.assertRaises(ValueError):verify(token,**{**args,**change})
    def test_source_gate_catalogue_alignment(self):
        # Static contract, not native behavior certification.
        import ast,re
        server=ast.parse((ROOT/'backend/accounts/academic_quota_views_m24.py').read_text())
        gates=next(ast.literal_eval(n.value) for n in server.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='LOCAL_FEATURES' for t in n.targets))
        client=(ROOT/'mobile/lib/services/academic_quota_m24.dart').read_text().split('featureGates=<String,String>{',1)[1].split('};',1)[0]
        self.assertEqual(gates,dict(re.findall(r"'([^']+)':'([^']+)'",client)))
    def test_source_window_guard_after_lock(self):
        s=(ROOT/'backend/accounts/academic_quota_m24.py').read_text().split('def consume(',1)[1].split('# Active objects',1)[0]
        self.assertLess(s.index('select_for_update'),s.index('now=now or timezone.now()'))
        self.assertLess(s.index('expected_window is not None'),s.index('AcademicUsageM24.objects.create'))
    def test_source_no_refill_and_offline_replay_guard(self):
        s=(ROOT/'mobile/lib/services/academic_offline_pack_r99.dart').read_text()
        self.assertIn("if(ids is! List||ids.isEmpty||!ids.every(valid.contains))",s)
        self.assertIn("g['blocked']=true",s)
        self.assertIn("if(g['reported']==spent)continue",s)
        self.assertIn("revision<floor",s)
        self.assertIn("payload['device_key_id']!=device",s)
