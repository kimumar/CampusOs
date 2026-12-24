"""Django integration gates; must run with the full regression suite."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

@override_settings(CW_TRUST_ENABLED=False, CW_TRUST_REQUIRED=False)
class AcademicM02RuntimeTests(TestCase):
    url='/api/v1/auth/academic/exam-rescue/preview/'
    def setUp(self):
        self.free=get_user_model().objects.create_user('free-m02@example.test',email_verified=True)
        self.paid=get_user_model().objects.create_user('paid-m02@example.test',email_verified=True,paid_until=timezone.now()+timedelta(days=2))
        self.client=APIClient()
        self.payload={'daily_available_minutes':90,'topics':[{'topic':'Revision','exam_date':(timezone.now()+timedelta(days=4)).date().isoformat(),'estimated_minutes':60}]}
    def test_unauthenticated_denied(self):
        self.assertIn(self.client.post(self.url,self.payload,format='json').status_code,(401,403))
    def test_free_limited(self):
        self.client.force_authenticate(self.free)
        r=self.client.post(self.url,self.payload,format='json');self.assertEqual(r.status_code,200);self.assertTrue(r.data['quota']['limited']);self.assertEqual(r.data['scheduled_minutes'],60)
    def test_paid_plan_private(self):
        self.client.force_authenticate(self.paid)
        r=self.client.post(self.url,self.payload,format='json')
        self.assertEqual(r.status_code,200);self.assertEqual(r.data['scheduled_minutes'],60);self.assertTrue({'private','no-store'} <= {directive.strip().lower() for directive in r['Cache-Control'].split(',')})
    def test_invalid_request(self):
        self.client.force_authenticate(self.paid)
        self.assertEqual(self.client.post(self.url,{},format='json').status_code,400)
    def test_revoked_access_rechecked(self):
        self.client.force_authenticate(self.paid)
        from .account_changes055g import change_account
        change_account(self.paid.pk,{'paid_until':timezone.now()-timedelta(seconds=1)})
        r=self.client.post(self.url,self.payload,format='json');self.assertEqual(r.status_code,200);self.assertTrue(r.data['quota']['limited'])
        change_account(self.paid.pk,{'email_verified':False})
        self.assertEqual(self.client.post(self.url,self.payload,format='json').status_code,403)
