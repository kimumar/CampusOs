from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory, force_authenticate
from accounts.models import StudentUser
from .models import DailyProgress
from .views import upload_progress
from unittest.mock import patch
from django.db import connection
from django.test.utils import CaptureQueriesContext


class PulseDeltaR95(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_user(email='pulse-owner@example.invalid',password='fixture-only',email_verified=True)
        self.other=StudentUser.objects.create_user(email='pulse-other@example.invalid',password='fixture-only',email_verified=True)
        self.day=timezone.localdate()
        self.factory=APIRequestFactory()
    def send(self,base,assigned=3,completed=1,user=None):
        request=self.factory.post('/',{'version':2,'days':[{'date':self.day.isoformat(),'assigned':assigned,'completed':completed,'base':base}]},format='json')
        force_authenticate(request,user=user or self.owner)
        with patch('campus_pulse.views._is_subscribed',return_value=True):
            response=upload_progress(request)
        import json
        self.assertEqual(response.status_code,200)
        return json.loads(response.content)['days'][0]
    def test_replay_conflict_and_valid_base(self):
        self.assertEqual(self.send(None)['state'],'accepted')
        before=DailyProgress.objects.get(user=self.owner,study_date=self.day).updated_at
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.send(None)['state'],'accepted')
        self.assertFalse(any('update "campus_pulse_dailyprogress"' in q['sql'].lower() for q in queries.captured_queries))
        self.assertEqual(DailyProgress.objects.get(user=self.owner,study_date=self.day).updated_at,before)
        self.assertEqual(self.send(None,completed=2)['state'],'conflict')
        self.assertEqual(self.send({'assigned':3,'completed':1},completed=2)['state'],'accepted')
        self.assertEqual(self.send({'assigned':3,'completed':1},completed=0)['state'],'conflict')
        self.assertEqual(DailyProgress.objects.get(user=self.owner,study_date=self.day).completed,2)
    def test_account_snapshot_isolation(self):
        self.send(None,completed=3,user=self.other)
        request=self.factory.get('/');force_authenticate(request,user=self.owner)
        with patch('campus_pulse.views._is_subscribed',return_value=True):response=upload_progress(request)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response['Cache-Control'],'private, no-store')
        import json
        self.assertEqual(json.loads(response.content)['days'],[])
    def test_denied_before_any_write(self):
        request=self.factory.post('/',{'version':2,'days':[]},format='json');force_authenticate(request,user=self.owner)
        with patch('campus_pulse.views._is_subscribed',return_value=False):response=upload_progress(request)
        self.assertEqual(response.status_code,403)
        self.assertFalse(DailyProgress.objects.exists())
