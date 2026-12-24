"""Native acceptance fixtures for R61; run against a disposable Django database."""
from datetime import datetime, timezone
from unittest.mock import patch
from django.test import TestCase
from .models import StudentUser, AcademicUsageM24
from .academic_quota_m24 import consume, active_slot, usage_snapshot, QuotaExceeded

class GroupBQuotaR61(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user(email='quota-r61@example.test',password='SyntheticTest123!',email_verified=True)
        self.clock=datetime(2026,12,9,12,tzinfo=timezone.utc)
        self.state={'features':{'academics':True},'paid_access':False}
        p=patch('cwic.access056.decisions',return_value=self.state);p.start();self.addCleanup(p.stop)
        # These metering fixtures isolate quota arithmetic from the independent route/legal policy.
        for path,value in [('cwic.access056.allowed',True),('accounts.remote_enforcement_m11_r36.pending_required',False)]:
            p=patch(path,return_value=value);p.start();self.addCleanup(p.stop)
    def test_reservation_same_operation_only_once(self):
        payload={'local_operation':'offline-unit-1'}
        self.assertEqual(consume(self.user,'ocr',payload,3,now=self.clock)['remaining'],2)
        self.assertEqual(consume(self.user,'ocr',payload,3,now=self.clock)['remaining'],2)
        with self.assertRaises(ValueError):consume(self.user,'ocr',payload,2,now=self.clock)
        with self.assertRaises(QuotaExceeded):consume(self.user,'ocr',{'local_operation':'another'},3,now=self.clock)
        self.assertEqual(usage_snapshot(self.user,self.clock)['features']['ocr']['used'],3)
    def test_plus_bypasses_quota_without_creating_usage(self):
        self.state['paid_access']=True
        self.assertFalse(consume(self.user,'ocr',{'local_operation':'plus'},100,now=self.clock)['limited'])
        self.assertFalse(AcademicUsageM24.objects.filter(user=self.user).exists())
        self.assertIsNone(usage_snapshot(self.user,self.clock)['features']['ocr']['remaining'])
    def test_account_wide_active_slots_and_release(self):
        active_slot(self.user,'saved_cgpa_scenarios','scenario1',now=self.clock)
        active_slot(self.user,'saved_cgpa_scenarios','scenario1',now=self.clock)
        active_slot(self.user,'saved_cgpa_scenarios','scenario2',now=self.clock)
        with self.assertRaises(QuotaExceeded):active_slot(self.user,'saved_cgpa_scenarios','scenario3',now=self.clock)
        active_slot(self.user,'saved_cgpa_scenarios','scenario1',release=True,now=self.clock)
        self.assertTrue(active_slot(self.user,'saved_cgpa_scenarios','scenario3',now=self.clock)['reserved'])
    def test_access_denied_and_release_preserved(self):
        active_slot(self.user,'saved_cgpa_scenarios','scenario1',now=self.clock)
        self.state['features']['academics']=False
        with self.assertRaises(PermissionError):consume(self.user,'ocr',{},now=self.clock)
        with self.assertRaises(PermissionError):active_slot(self.user,'saved_cgpa_scenarios','scenario2',now=self.clock)
        self.assertTrue(active_slot(self.user,'saved_cgpa_scenarios','scenario1',release=True,now=self.clock)['released'])

    def test_recover_lost_scenario_slot_without_affecting_other_account(self):
        from .academic_quota_m24 import release_saved_reservation
        other=StudentUser.objects.create_user(email='other-r62@example.test',password='SyntheticTest123!',email_verified=True)
        active_slot(self.user,'saved_cgpa_scenarios','lost',now=self.clock)
        active_slot(other,'saved_cgpa_scenarios','lost',now=self.clock)
        handle=usage_snapshot(self.user,self.clock)['saved_scenarios'][0]['handle']
        self.assertTrue(release_saved_reservation(self.user,handle)['released'])
        self.assertFalse(usage_snapshot(self.user,self.clock)['saved_scenarios'])
        self.assertEqual(len(usage_snapshot(other,self.clock)['saved_scenarios']),1)
        self.assertTrue(release_saved_reservation(self.user,handle)['released'])
        with self.assertRaises(ValueError):release_saved_reservation(self.user,'bad')

    def test_legacy_challenge_reconciliation_is_bounded_and_idempotent(self):
        from .academic_quota_m24 import reconcile_personal_challenges
        starts={'consistency':'2026-12-08','comeback':'2026-12-07','hours':'2026-12-06'}
        first=reconcile_personal_challenges(self.user,starts,self.clock)['challenges']
        self.assertEqual(sum(v['status']=='active' for v in first.values()),2)
        self.assertEqual(sum(v['status']=='closed' for v in first.values()),1)
        self.assertEqual(reconcile_personal_challenges(self.user,starts,self.clock)['challenges'],first)
        self.assertEqual(usage_snapshot(self.user,self.clock)['features']['active_challenges']['used'],2)
        with self.assertRaises(ValueError):reconcile_personal_challenges(self.user,{'hours':'2027-01-01'},self.clock)

    def test_saved_inspection_is_account_scoped_and_status_complete(self):
        from .academic_quota_m24 import inspect_saved_scenarios
        from .academic_quota_rules_m24 import CATALOGUE
        from uuid import uuid4
        own,foreign=str(uuid4()),str(uuid4())
        other=StudentUser.objects.create_user(email='other-r63@example.test',password='SyntheticTest123!',email_verified=True)
        active_slot(self.user,'saved_cgpa_scenarios',own,now=self.clock)
        active_slot(other,'saved_cgpa_scenarios',foreign,now=self.clock)
        self.assertEqual(inspect_saved_scenarios(self.user,[own,foreign])['active'],[own])
        self.assertEqual(set(usage_snapshot(self.user,self.clock)['features']),set(CATALOGUE))
