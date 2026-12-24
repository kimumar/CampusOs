"""Native acceptance fixture staged separately from portable source evidence."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate
from cwic.models import DomainEvent
from .models import StudentUser
from . import campaigns_r64 as svc, integrity_r151 as i
from .assessment_guard_views_r155 import api_access

@override_settings(CW_TRUST_ENABLED=False)
class ProtectedAdmissionNative(TestCase):
    def test_account_scoped_no_store_deadline_and_ordinary_parity(self):
        student=StudentUser.objects.create_user(email='r155-admission@example.invalid',email_verified=True)
        other=StudentUser.objects.create_user(email='r155-other@example.invalid',email_verified=True)
        now=timezone.now()
        def access(user):
            req=APIRequestFactory().get('/api/academic/assessment-access/')
            force_authenticate(req,user=user)
            response=api_access(req)
            self.assertEqual(response.status_code,200)
            self.assertIn('no-store',response['Cache-Control'])
            return response.data['protected']
        def attempt(identity, protected):
            return svc.append('timed_attempt',identity,{'campaign':'r155-fixture','entrant':str(student.pk),'started_at':now.isoformat(),'deadline':(now+timedelta(minutes=5)).isoformat(),**({'integrity_policy':1} if protected else {})},student)
        attempt('ordinary',False);self.assertFalse(access(student))
        row=attempt('protected',True);self.assertTrue(access(student));self.assertFalse(access(other))
        with patch('django.utils.timezone.now',return_value=now+timedelta(minutes=5)):
            self.assertFalse(access(student))
        self.assertTrue(DomainEvent.objects.filter(pk=row.pk).exists())
    def test_prompt_pattern_handles_whitespace_case_and_regex_metacharacters(self):
        import re
        pattern=i.prompt_pattern('A + B?')
        self.assertIsNotNone(re.search(pattern,'  a\t+  b? ',re.I))
        self.assertIsNone(re.search(pattern,'A + BC?',re.I))
