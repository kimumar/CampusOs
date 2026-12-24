from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from accounts.models import StudentUser, GrowthFocusM03
from accounts.campaign_delivery_r65 import placement_context_allowed

class ADS02ContextORMTests(TestCase):
    def setUp(self):
        self.student=StudentUser.objects.create_user(email='ads02-student@example.invalid',email_verified=True)
        self.now=timezone.now()
        self.base={'features':{'connect':True,'academics':True,'campus_life':True,'daily_missions':True},'paid_access':False}

    @patch('cwic.access056.decisions')
    @patch('accounts.group_f_r75.privacy_ready',return_value=True)
    @patch('accounts.assessment_guard_r147.active',return_value=False)
    def test_free_student_without_focus_or_assessment_can_receive_eligible_placement(self,active,privacy,decisions):
        decisions.return_value=self.base
        self.assertTrue(placement_context_allowed(self.student,'campus_life',self.now))

    @patch('cwic.access056.decisions')
    @patch('accounts.group_f_r75.privacy_ready',return_value=True)
    @patch('accounts.assessment_guard_r147.active',return_value=False)
    def test_plus_and_lifetime_entitlements_never_receive_unsolicited_placement(self,active,privacy,decisions):
        decisions.return_value={**self.base,'paid_access':True}
        self.assertFalse(placement_context_allowed(self.student,'campus_life',self.now))
        active.assert_not_called()

    @patch('cwic.access056.decisions')
    @patch('accounts.group_f_r75.privacy_ready',return_value=True)
    @patch('accounts.assessment_guard_r147.active',return_value=True)
    def test_active_timed_assessment_suppresses_placement(self,active,privacy,decisions):
        decisions.return_value=self.base
        self.assertFalse(placement_context_allowed(self.student,'daily_missions',self.now))

    @patch('cwic.access056.decisions')
    @patch('accounts.group_f_r75.privacy_ready',return_value=True)
    @patch('accounts.assessment_guard_r147.active',return_value=False)
    def test_active_focus_suppresses_placement(self,active,privacy,decisions):
        decisions.return_value=self.base
        GrowthFocusM03.objects.create(user=self.student,started_at=self.now-timedelta(minutes=2),study_day=self.now.astimezone().date(),state='open')
        # Focus day is Africa/Lagos; use the same local day as the placement policy.
        from zoneinfo import ZoneInfo
        row=GrowthFocusM03.objects.get(user=self.student)
        row.study_day=self.now.astimezone(ZoneInfo('Africa/Lagos')).date();row.save(update_fields=['study_day'])
        self.assertFalse(placement_context_allowed(self.student,'campus_life',self.now))

    @patch('cwic.access056.decisions')
    @patch('accounts.group_f_r75.privacy_ready',return_value=True)
    @patch('accounts.assessment_guard_r147.active',return_value=False)
    def test_completed_focus_does_not_suppress_later_placement(self,active,privacy,decisions):
        decisions.return_value=self.base
        from zoneinfo import ZoneInfo
        GrowthFocusM03.objects.create(user=self.student,started_at=self.now-timedelta(minutes=40),finished_at=self.now-timedelta(minutes=15),study_day=self.now.astimezone(ZoneInfo('Africa/Lagos')).date(),state='complete')
        self.assertTrue(placement_context_allowed(self.student,'campus_life',self.now))

    def test_unknown_placement_fails_closed(self):
        self.assertFalse(placement_context_allowed(self.student,'unknown-placement',self.now))
