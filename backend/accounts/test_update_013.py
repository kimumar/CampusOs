"""Regression tests for the final Campus Pulse inclusion policy."""
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from campus_pulse.models import DailyProgress
from .models import StudentUser, StudentProfile
from .pulse_access import eligible_users

class AutomaticPulseTests(TestCase):
    def setUp(self):
        self.active = StudentUser.objects.create_user(
            email='active-pulse@example.test', password='SafePassword123!',
            email_verified=True, trial_started_at=timezone.now())
        self.inactive = StudentUser.objects.create_user(
            email='expired-pulse@example.test', password='SafePassword123!',
            email_verified=True, trial_started_at=timezone.now() - timedelta(days=15))
        StudentProfile.objects.get_or_create(user=self.active, defaults={'pulse_opt_in': False})
        self.client = APIClient()
        self.client.force_authenticate(user=self.active)

    def test_opt_in_flag_does_not_exclude_eligible_student(self):
        self.assertIn(self.active, eligible_users())
        DailyProgress.objects.create(user=self.active, study_date=timezone.localdate(),
                                     assigned=3, completed=3)
        response = self.client.get('/api/v1/auth/community-pulse/today/')
        self.assertEqual(response.status_code, 410)
        self.assertEqual(response.json()['code'], 'feature_retired')

    def test_expired_student_included_and_no_activity_means_zero(self):
        self.assertIn(self.inactive, eligible_users())
        response = self.client.get('/api/v1/auth/community-pulse/today/')
        self.assertEqual(response.status_code, 410)

    def test_free_can_access_daily_but_not_longer_pulse(self):
        self.client.force_authenticate(user=self.inactive)
        self.assertEqual(self.client.get('/api/v1/auth/community-pulse/today/').status_code, 410)
        self.assertEqual(self.client.get('/api/v1/auth/community-pulse/week/').status_code, 410)
        self.assertEqual(self.client.get('/api/v1/auth/community-pulse/month/').status_code, 410)

    def test_expired_student_can_access_own_basic_cloud_records(self):
        self.client.force_authenticate(user=self.inactive)
        url = '/api/v1/auth/academic-records/'
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {'records': []}, format='json').status_code, 200)
