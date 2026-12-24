"""Focused portable behavior + source wiring checks, not ORM/Dart execution."""
import sys, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from cwic.entitlement_reconcile_rules056 import expiry_before_refunded_period
from cwic.signing import issue, verify
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

NOW=datetime(2026,12,13,5,0,tzinfo=timezone.utc)
DAY=timedelta(days=1)

class RefundedPeriod(unittest.TestCase):
    def test_future_gap_caps_certificate_without_destroying_renewal(self):
        end=NOW+4*DAY; start=NOW+DAY; stop=NOW+2*DAY
        self.assertEqual(expiry_before_refunded_period(end,NOW,[(start,stop)]),start)
        self.assertIsNone(expiry_before_refunded_period(end,start,[(start,stop)]))
        self.assertEqual(expiry_before_refunded_period(end,stop,[(start,stop)]),end)
    def test_active_reversal_denies_even_with_future_renewal(self):
        self.assertIsNone(expiry_before_refunded_period(NOW+4*DAY,NOW,[(NOW-DAY,NOW+DAY)]))
    def test_no_reversed_interval_does_not_erase_legacy_projection(self):
        self.assertEqual(expiry_before_refunded_period(NOW+DAY,NOW,[]),NOW+DAY)
    def test_earliest_gap_order_independent(self):
        intervals=[(NOW+3*DAY,NOW+4*DAY),(NOW+DAY,NOW+2*DAY)]
        for rows in (intervals,intervals[::-1]):
            self.assertEqual(expiry_before_refunded_period(NOW+5*DAY,NOW,rows),NOW+DAY)
    def test_invalid_and_expired_time_fail_closed(self):
        for rows in ([(NOW,NOW)],[(NOW.replace(tzinfo=None),NOW+DAY)],[(None,NOW+DAY)]):
            self.assertIsNone(expiry_before_refunded_period(NOW+4*DAY,NOW,rows))
        self.assertIsNone(expiry_before_refunded_period('bad',NOW,[]))
        self.assertIsNone(expiry_before_refunded_period(NOW+DAY,NOW.replace(tzinfo=None),[]))
        self.assertEqual(expiry_before_refunded_period(NOW,NOW,[]),NOW)

class SignedScope(unittest.TestCase):
    def setUp(self):
        self.key=Ed25519PrivateKey.generate()
        self.args=dict(public_keys={'key':self.key.public_key()},account='a',device_key_id='d',now=NOW,minimum_version=2,expected_version=2,required_scope='premium')
    def token(self, scopes, version=2):
        return issue(self.key,account='a',device_key_id='d',key_id='key',now=NOW,paid_until=NOW+DAY,scope=scopes,entitlement_version=version,hours=24)
    def test_trial_certificate_cannot_authorize_premium(self):
        token=self.token(['academics'])
        self.assertEqual(verify(token,**(self.args|{'required_scope':'academics'}))['scope'],['academics'])
        with self.assertRaises(ValueError):verify(token,**self.args)
    def test_premium_certificate_exact_version_account_device_and_expiry(self):
        token=self.token(['academics','premium'])
        self.assertIn('premium',verify(token,**self.args)['scope'])
        for change in ({'expected_version':3},{'expected_version':1},{'minimum_version':3},{'device_key_id':'other'},{'account':'other'},{'now':NOW+DAY}):
            with self.subTest(change=change),self.assertRaises(ValueError):verify(token,**(self.args|change))
        with self.assertRaises(ValueError):verify(self.token(['academics','premium'],3),**self.args)
    def test_quota_scope_is_not_premium(self):
        with self.assertRaises(ValueError):verify(self.token(['quota:ocr']),**self.args)
    def test_client_requires_signed_scope_and_exact_version(self):
        auth=(ROOT/'mobile/lib/services/auth_api.dart').read_text()
        trust=(ROOT/'mobile/lib/services/trust052.dart').read_text()
        server=(ROOT/'backend/cwic/trust052.py').read_text()
        self.assertIn("requiredScope:'premium',expectedVersion:version",auth)
        self.assertIn('_signedPremiumExpiry?.isAfter(_trustedNow())==true',auth)
        self.assertIn("version!=Subscription055i.snapshot(result)?['entitlement_version']",auth)
        self.assertIn('version!=expectedVersion',trust)
        self.assertIn("scope=['academics','premium'] if access['paid_access']",server)
    def test_legacy_expiry_uses_only_canonical_projection(self):
        auth=(ROOT/'mobile/lib/services/auth_api.dart').read_text().split('static DateTime? get offlineAccessUntil',1)[1].split('static bool get _onlineEntitled',1)[0]
        self.assertNotIn("account?['paid_until']",auth)
        self.assertIn("status['expires_at']",auth)
        self.assertIn("status['academic_access'] != true",auth)

if __name__=='__main__':unittest.main()
