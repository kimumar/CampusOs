"""Staged Django integration cases for R196; synthetic accounts and transactions."""
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from .models import StudentUser
from .pulse_access import eligible_users, is_eligible
from cwic.models import University, Department, AcademicUnit, AcademicMembership, FeatureSwitch
from cwic.access056 import decisions
from rest_framework.test import APIClient

class PulseParity(TestCase):
    def setUp(self):
        self.free=StudentUser.objects.create_user(email='r196-free@example.test',email_verified=True)
        self.lifetime=StudentUser.objects.create_user(email='r196-life@example.test',email_verified=True,complimentary_lifetime=True)
        self.inactive=StudentUser.objects.create_user(email='r196-inactive@example.test',email_verified=True,is_active=False)
        self.unverified=StudentUser.objects.create_user(email='r196-unverified@example.test',email_verified=False)
        self.owner=StudentUser.objects.create_superuser(email='r196-owner@example.test',password='synthetic')
    def assert_parity(self):
        ids=set(eligible_users().values_list('pk',flat=True))
        for user in (self.free,self.lifetime,self.inactive,self.unverified):
            self.assertEqual(user.pk in ids,is_eligible(user))
    def test_daily_and_premium_periods_and_cache(self):
        self.assert_parity()
        client=APIClient();client.force_authenticate(self.free)
        daily=client.get('/api/v1/auth/community-pulse/today/')
        self.assertEqual(daily.status_code,410)
        self.assertIn('no-store',daily['Cache-Control'])
        self.assertEqual(client.get('/api/v1/auth/community-pulse/week/').status_code,410)
        client.force_authenticate(self.lifetime)
        self.assertEqual(client.get('/api/v1/auth/community-pulse/week/').status_code,410)
    def test_global_and_verified_scope_switches(self):
        university=University.objects.create(code='r196-school',name='Synthetic school')
        department=Department.objects.create(code='r196-dept',name='Synthetic department')
        unit=AcademicUnit.objects.create(university=university,department=department,faculty='Synthetic faculty')
        AcademicMembership.objects.create(user=self.free,unit=unit,level='100',verified=True)
        FeatureSwitch.objects.create(feature='pulse',university=university,enabled=False,changed_by=self.owner)
        self.assert_parity();self.assertFalse(is_eligible(self.free));self.assertTrue(is_eligible(self.lifetime))
        FeatureSwitch.objects.create(feature='pulse',enabled=False,changed_by=self.owner)
        self.assert_parity();self.assertFalse(eligible_users().exists())
