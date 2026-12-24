import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from .subscription_rules055i import snapshot, FREE, PREMIUM, PAID_ONLY

class EntitlementMatrixM01(unittest.TestCase):
    now=datetime(2026,12,6,tzinfo=timezone.utc)
    def account(self, **kw):
        return SimpleNamespace(**(dict(is_authenticated=True,is_active=True,email_verified=True,complimentary_lifetime=False,paid_until=None,complimentary_until=None,trial_expires_at=None,trial_started_at=None,trial_duration_days=3)|kw))
    def assert_features(self, user, expected):
        result=snapshot(user,self.now)
        self.assertEqual({f for f,v in result['features'].items() if v}, expected)
        return result
    def test_free_complete_catalogue(self):
        result=self.assert_features(self.account(),FREE)
        self.assertFalse(result['academic_access']);self.assertFalse(result['paid_access'])
        self.assertTrue({'account','connect','circles','worklife'} <= FREE)
        self.assertTrue({'gigs','opportunities','cv'} <= PAID_ONLY)
    def test_expired_returns_to_free(self):
        self.assert_features(self.account(paid_until=self.now),FREE)
        self.assert_features(self.account(complimentary_until=self.now),FREE)
        self.assert_features(self.account(trial_expires_at=self.now),FREE)
    def test_paid_and_complimentary_complete_catalogue(self):
        for fields in ({'paid_until':self.now+timedelta(seconds=1)},{'complimentary_until':self.now+timedelta(days=1)},{'complimentary_lifetime':True}):
            self.assert_features(self.account(**fields),FREE|PREMIUM|PAID_ONLY)
    def test_academic_trial_never_grants_career(self):
        self.assert_features(self.account(trial_started_at=self.now,trial_expires_at=self.now+timedelta(days=3)),FREE|PREMIUM)
    def test_unverified_inactive_anonymous_never_unlocked(self):
        for key in ('is_authenticated','is_active','email_verified'):
            self.assert_features(self.account(**{key:False,'complimentary_lifetime':True}),set())
    def test_future_trial_does_not_activate(self):
        self.assert_features(self.account(trial_started_at=self.now+timedelta(days=1),trial_expires_at=self.now+timedelta(days=4)),FREE)
    def test_google_grant_preserves_independent_rights(self):
        end=self.now+timedelta(days=10);legacy=self.now+timedelta(days=20)
        self.assertEqual(self.assert_features(self.account(google_paid_until=end),FREE|PREMIUM|PAID_ONLY)['expires_at'],end)
        self.assertEqual(self.assert_features(self.account(paid_until=legacy,google_paid_until=end),FREE|PREMIUM|PAID_ONLY)['expires_at'],legacy)
        self.assert_features(self.account(paid_until=legacy,google_paid_until=None),FREE|PREMIUM|PAID_ONLY)
        self.assert_features(self.account(google_paid_until=self.now),FREE)
        self.assert_features(self.account(google_paid_until=None,complimentary_lifetime=True),FREE|PREMIUM|PAID_ONLY)
