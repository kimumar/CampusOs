"""Portable refund boundary behavior and explicit source-wiring checks."""
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cwic.entitlement_reconcile_rules056 import expiry_before_refunded_period as expiry
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,13,tzinfo=timezone.utc)
D=timedelta(days=1)

def t(n):return NOW+n*D

class OverlappingRefunds(unittest.TestCase):
    def test_valid_record_covers_refunded_period(self):
        self.assertEqual(expiry(t(10),NOW,[(t(-1),t(3))],[(t(-2),t(4))]),t(10))
    def test_valid_record_covers_only_current_slice(self):
        self.assertEqual(expiry(t(10),NOW,[(t(-1),t(4))],[(t(-1),t(2))]),t(2))
    def test_future_positive_period_cannot_bridge_current_gap(self):
        self.assertIsNone(expiry(t(10),NOW,[(t(-1),t(4))],[(t(1),t(5))]))
    def test_adjacent_positive_periods_cover_gap(self):
        self.assertEqual(expiry(t(10),NOW,[(t(1),t(5))],[(t(3),t(5)),(t(1),t(3))]),t(10))
    def test_disconnected_positive_periods_leave_first_gap(self):
        self.assertEqual(expiry(t(10),NOW,[(t(1),t(5))],[(t(1),t(2)),(t(3),t(6))]),t(2))
    def test_no_refund_does_not_extend_projection(self):
        self.assertEqual(expiry(t(1),NOW,[],[(t(-1),t(9))]),t(1))
    def test_malformed_positive_period_fails_closed(self):
        self.assertIsNone(expiry(t(1),NOW,[(t(0),t(1))],[(None,t(1))]))
    def test_overlapping_refunds_order_independent(self):
        rows=[(t(1),t(4)),(t(3),t(6))]
        for r in (rows,rows[::-1]):self.assertEqual(expiry(t(10),NOW,r,[(t(1),t(5))]),t(5))

class Wiring(unittest.TestCase):
    def test_pulse_aggregate_uses_verified_accounts_and_switches(self):
        text=(ROOT/'backend/accounts/pulse_access.py').read_text()
        self.assertIn("StudentUser.objects.filter(email_verified=True, is_active=True)",text)
        self.assertIn("policy['maintenance_mode']",text)
        self.assertIn('AcademicMembership.objects.filter(verified=True',text)
        self.assertNotIn('paid_until',text)
    def test_pulse_response_uncacheable(self):
        text=(ROOT/'backend/campus_pulse/views.py').read_text()
        self.assertIn('@never_cache\n@api_view(["GET"])',text)
        self.assertIn("status=410",text)
    def test_client_retires_pulse_and_rejects_missing_projection(self):
        text=(ROOT/'mobile/lib/services/auth_api.dart').read_text()
        self.assertIn("if(_signingOut || policy==null || !Subscription055i.permits(account,'account'))return false;",text)
        self.assertIn("if(feature=='pulse')return false;",text)
        self.assertNotIn("communityPulse(",text)
        self.assertIn('static bool get currentPremiumAccess =>',text)
        self.assertIn('CampusTrust.enabled && _offlineMode && _signedPremiumExpiry?.isAfter(_trustedNow())==true',text)
        home=(ROOT/'mobile/lib/screens/home_screen.dart').read_text()
        self.assertNotIn('communityPulse(',home)
        self.assertIn('_reviewProgressR96',home)
    def test_welcome_uses_canonical_projection(self):
        text=(ROOT/'backend/accounts/launch_views.py').read_text()
        self.assertIn("'paid': access['paid_access']",text)
        self.assertIn("'sponsored':access['state']=='sponsored'",text)
