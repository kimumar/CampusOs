"""M28B portable tests for the frozen R193 entitlement criteria.
These do not substitute for Django ORM or Flutter runtime acceptance.
"""
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from pathlib import Path
from cwic.subscription_rules055i import snapshot, current_expiry, trial_expiry
from cwic.entitlement_reconcile_rules056 import refundable_tail_boundary
from cwic.generation_entitlement_r99 import eligible
from accounts.renewal_rules056 import reminder_for_user
from cwic.ai_quota_rules_m25b import quota_limits, lane_allocation, request_hash, reserve_decision

NOW=datetime(2026,12,13,4,0,tzinfo=timezone.utc)
END=NOW+timedelta(days=5)
START=NOW-timedelta(days=25)
ROOT=Path(__file__).resolve().parents[2]

def user(**fields):
    return SimpleNamespace(**(dict(is_authenticated=True,is_active=True,email_verified=True,
        complimentary_lifetime=False,paid_until=None,google_paid_until=None,
        complimentary_until=None,ambassador_until=None,sponsored_until=None,
        trial_expires_at=None,trial_started_at=None,trial_duration_days=3)|fields))

class EntitlementBoundaries(unittest.TestCase):
    def test_exact_expiry_all_finite_sources(self):
        for field in ('paid_until','google_paid_until','complimentary_until','ambassador_until','sponsored_until'):
            with self.subTest(field=field):
                u=user(**{field:END});self.assertTrue(snapshot(u,END-timedelta(microseconds=1))['paid_access'])
                self.assertFalse(snapshot(u,END)['paid_access'])
    def test_malformed_timestamps_fail_closed(self):
        for field in ('paid_until','google_paid_until','complimentary_until','ambassador_until','sponsored_until','trial_expires_at'):
            for bad in ('2035-01-01T00:00:00Z',False,1,END.replace(tzinfo=None)):
                with self.subTest(field=field,bad=bad):
                    state=snapshot(user(**{field:bad}),NOW)
                    self.assertFalse(state['paid_access']);self.assertFalse(state['academic_access'])
    def test_independent_valid_grants_survive_malformed_peer(self):
        for fields in (dict(paid_until='bad',google_paid_until=END),dict(paid_until=END,sponsored_until='bad'),dict(paid_until='bad',complimentary_lifetime=True),dict(paid_until=NOW,sponsored_until=END)):
            self.assertTrue(snapshot(user(**fields),NOW)['paid_access'])
    def test_bad_clock_denies_even_lifetime(self):
        for clock in (None,0,'now',NOW.replace(tzinfo=None)):
            self.assertFalse(snapshot(user(complimentary_lifetime=True),clock)['paid_access'])
        self.assertFalse(eligible(user(complimentary_lifetime=True),NOW.replace(tzinfo=None)))
    def test_invalid_explicit_trial_not_reinterpreted(self):
        u=user(trial_started_at=NOW,trial_expires_at='bad')
        self.assertIsNone(trial_expiry(u));self.assertFalse(snapshot(u,NOW)['academic_access'])
    def test_legacy_trial_duration_not_truncated(self):
        u=user(trial_started_at=NOW-timedelta(days=300),trial_duration_days=365)
        self.assertTrue(snapshot(u,NOW)['academic_access'])
        self.assertFalse(snapshot(u,NOW)['paid_access'])
    def test_future_or_malformed_trial_start_denied(self):
        for start in (NOW+timedelta(seconds=1),NOW.replace(tzinfo=None),'bad'):
            self.assertFalse(snapshot(user(trial_started_at=start,trial_expires_at=END),NOW)['academic_access'])
    def test_trial_cannot_extend_premium(self):
        u=user(paid_until=NOW+timedelta(hours=1),trial_expires_at=END)
        self.assertEqual(snapshot(u,NOW)['paid_expires_at'],u.paid_until)
        self.assertFalse(snapshot(u,u.paid_until)['paid_access'])
        self.assertTrue(snapshot(u,u.paid_until)['academic_access'])
    def test_sponsored_and_lifetime_parity(self):
        a=snapshot(user(paid_until=END),NOW)
        for u in (user(sponsored_until=END),user(complimentary_lifetime=True)):
            self.assertEqual(snapshot(u,NOW)['features'],a['features'])
    def test_reminder_sponsored_and_overlap_suppressed(self):
        soon=NOW+timedelta(days=1)
        for u in (user(sponsored_until=soon),user(sponsored_until=soon,paid_until=soon),user(complimentary_lifetime=True,paid_until=soon)):
            self.assertIsNone(reminder_for_user(u,NOW))
        self.assertEqual(reminder_for_user(user(paid_until=soon),NOW),'upcoming')
    def test_reminder_invalid_date_denied(self):
        self.assertIsNone(reminder_for_user(user(paid_until='bad'),NOW))
    def test_shared_quotas_no_tier_specific_idempotency_key(self):
        self.assertEqual(quota_limits('free'),{'core_daily':30,'generation_daily':0,'generation_monthly':0})
        self.assertEqual(quota_limits('plus'),{'core_daily':150,'generation_daily':10,'generation_monthly':200})
        self.assertEqual(lane_allocation(7200,'free_promo'),0)
        rid='00000000-0000-4000-8000-000000000001'
        a=request_hash('x'*32,'a','generation',rid,{'tier':'free'});b=request_hash('x'*32,'a','generation',rid,{'tier':'plus'})
        self.assertEqual(a,b)
    def test_mobile_guard_statically_wired(self):
        helper=(ROOT/'mobile/lib/services/subscription055i.dart').read_text()
        auth=(ROOT/'mobile/lib/services/auth_api.dart').read_text()
        self.assertIn('if (status == null) return false;',helper)
        self.assertIn("Subscription055i.snapshot(account)?['advanced_generation_eligible']==true",auth)

class RefundBoundaries(unittest.TestCase):
    def setUp(self):
        self.a=START-timedelta(days=30);self.b=START;self.c=END;self.d=END+timedelta(days=30)
    def test_partial_prior_refund_does_not_prevent_full_tail_removal(self):
        self.assertEqual(refundable_tail_boundary(self.c,[(self.a,self.b,70000,10000),(self.b,self.c,70000,70000)]),self.b)
    def test_contiguous_reversed_tail_is_removed_together(self):
        self.assertEqual(refundable_tail_boundary(self.c,[(self.a,self.b,70000,70000),(self.b,self.c,70000,70000)]),self.a)
    def test_previously_removed_future_refund_can_be_ignored(self):
        self.assertEqual(refundable_tail_boundary(self.c,[(self.a,self.b,70000,0),(self.b,self.c,70000,70000),(self.c,self.d,70000,70000)]),self.b)
    def test_unreversed_later_payment_is_preserved(self):
        self.assertIsNone(refundable_tail_boundary(self.c,[(self.b,self.c,70000,70000),(self.c,self.d,70000,0)]))
        self.assertIsNone(refundable_tail_boundary(self.d,[(self.b,self.c,70000,70000),(self.c,self.d,70000,0)]))
    def test_invalid_and_overlapping_history_not_automatically_shortened(self):
        for intervals in ([(None,self.c,70000,70000)],[(self.b,self.c,70000,70001)],[(self.a,self.c,70000,70000),(self.b,self.d,70000,70000)],[(self.b,self.c,70000,69999)]):
            self.assertIsNone(refundable_tail_boundary(self.c,intervals))
    def test_independent_projection_boundary_must_match(self):
        self.assertIsNone(refundable_tail_boundary(self.d,[(self.b,self.c,70000,70000)]))
