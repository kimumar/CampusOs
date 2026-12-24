from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import StudentUser, GrowthEnrollmentM03, GrowthFocusM03, GrowthConsentM03
from .growth_server_m03 import review_retention

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=False)
class GrowthRuntimeM03(TestCase):
    path='/api/v1/auth/growth/goals/'
    def setUp(self):
        self.student=StudentUser.objects.create_user(email='growth-student@example.test',password='SyntheticOnlyM03!',email_verified=True)
        self.other=StudentUser.objects.create_user(email='growth-other@example.test',password='SyntheticOnlyM03!',email_verified=True)
        self.api=APIClient();self.api.force_authenticate(user=self.student)
    def act(self, action, **kwargs):return self.api.post(self.path,{'action':action,**kwargs},format='json')
    def test_free_join_is_idempotent_and_no_premium_grant(self):
        for _ in range(2):self.assertEqual(self.act('enroll',kind='consistency').status_code,200)
        self.assertEqual(GrowthEnrollmentM03.objects.count(),1)
        self.student.refresh_from_db();self.assertFalse(self.student.has_academic_access)
        self.assertFalse(GrowthConsentM03.objects.exists())
    def test_one_focus_and_no_early_credit(self):
        self.act('enroll',kind='consistency')
        a=self.act('start_focus').data['active_focus'];b=self.act('start_focus').data['active_focus']
        self.assertEqual(a['id'],b['id']);self.assertEqual(self.act('finish_focus',id=a['id']).status_code,409)
        self.assertEqual(GrowthFocusM03.objects.get(pk=a['id']).credited_minutes,0)
    def test_other_user_cannot_finish_focus(self):
        self.act('enroll',kind='consistency');a=self.act('start_focus').data['active_focus']
        self.api.force_authenticate(user=self.other)
        self.assertEqual(self.act('cancel_focus',id=a['id']).status_code,404)
        self.assertEqual(self.api.get(self.path).data['goals'],[])
    def test_consent_review_and_opt_out(self):
        self.assertEqual(self.act('consent',opted_in='true').status_code,400)
        self.act('consent',opted_in=True)
        self.assertEqual(review_retention()['reviewed'],1)
        self.assertTrue(self.api.get(self.path).data['prompt'])
        self.act('consent',opted_in=False);row=GrowthConsentM03.objects.get(user=self.student)
        self.assertFalse(row.opted_in);self.assertIsNone(row.last_activity_at);self.assertEqual(row.prompt_code,'')
        self.assertEqual(review_retention()['reviewed'],0)
    def test_unverified_access_denied(self):
        self.student.email_verified=False;self.student.save(update_fields=['email_verified'])
        self.assertEqual(self.act('enroll',kind='hours').status_code,403)
    def test_elapsed_completion_replay_is_idempotent(self):
        from unittest.mock import patch
        from datetime import datetime, timezone as tz
        start=datetime(2026,12,6,10,tzinfo=tz.utc)
        # Patch clock consistently in API and model creation; avoid midnight dependence.
        with patch('django.utils.timezone.now',return_value=start):
            self.act('enroll',kind='consistency');a=self.act('start_focus').data['active_focus']
        with patch('django.utils.timezone.now',return_value=start+timedelta(minutes=26)):
            self.assertEqual(self.act('finish_focus',id=a['id']).data['goals'][0]['value'],1)
            self.assertEqual(self.act('finish_focus',id=a['id']).data['goals'][0]['value'],1)
        self.assertEqual(GrowthFocusM03.objects.get(pk=a['id']).credited_minutes,25)
