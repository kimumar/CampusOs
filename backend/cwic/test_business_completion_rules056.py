import unittest
from datetime import datetime,timedelta,timezone
from accounts.renewal_rules056 import reminder_kind,public_origin,reminder_for_user
from types import SimpleNamespace
from .governance_rules056 import corrected_name

class BusinessCompletionRules056(unittest.TestCase):
    def setUp(self):self.now=datetime(2026,12,4,tzinfo=timezone.utc)
    def kind(self,paid=None,trial=None,access=False,complimentary=False):
        return reminder_kind(self.now,paid,trial,academic_access=access,complimentary=complimentary)
    def test_upcoming_paid_not_later_trial(self):
        self.assertEqual(self.kind(paid=self.now+timedelta(days=1),access=True),'upcoming')
        self.assertIsNone(self.kind(paid=self.now+timedelta(days=1),trial=self.now+timedelta(days=3),access=True))
        self.assertIsNone(self.kind(paid=self.now+timedelta(days=1),complimentary=True))
    def test_expiry_uses_latest_grant_and_cadence(self):
        for day in (0,1,2,6,13,27,41):
            self.assertEqual(self.kind(paid=self.now-timedelta(days=day,hours=1)),'paid_expired')
        for day in (3,4,5,14,28):
            self.assertIsNone(self.kind(paid=self.now-timedelta(days=day)))
        self.assertEqual(self.kind(paid=self.now-timedelta(days=50),trial=self.now-timedelta(days=1)),'trial_expired')
        self.assertIsNone(self.kind(paid=self.now-timedelta(days=1),access=True))
        self.assertIsNone(self.kind())
    def test_canonical_reminder_clock_and_complimentary_exclusion(self):
        u=SimpleNamespace(is_authenticated=True,is_active=True,email_verified=True,
            complimentary_lifetime=False,complimentary_until=self.now+timedelta(seconds=1),
            paid_until=self.now+timedelta(days=1),trial_expires_at=None,trial_started_at=None,
            trial_duration_days=3,trial_ends_at=None)
        self.assertIsNone(reminder_for_user(u,self.now))
        self.assertEqual(reminder_for_user(u,self.now+timedelta(seconds=2)),'upcoming')
        u.complimentary_lifetime=True
        self.assertIsNone(reminder_for_user(u,self.now+timedelta(seconds=2)))
        u.complimentary_lifetime=False;u.email_verified=False
        self.assertIsNone(reminder_for_user(u,self.now))
    def test_origin_only(self):
        self.assertEqual(public_origin('https://campus.example/'),'https://campus.example')
        for bad in ('http://campus.example','https://a@b.test/','https://a.test:99','https://a.test/x','https://a.test/?q=1','https://a.test/#x','https://a.test\\x','https://a.test\n'):
            self.assertIsNone(public_origin(bad))
    def test_name_change_validated(self):
        self.assertEqual(corrected_name('Old','  New  '),'New')
        self.assertEqual(corrected_name('Old',''),'')
        for a,b in [('Same','Same'),('', 'x'*101),('Old','A\nB'),(None,'New'),('Old',1)]:
            with self.assertRaises(ValueError):corrected_name(a,b)
