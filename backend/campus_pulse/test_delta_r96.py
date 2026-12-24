import json
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory,force_authenticate
from unittest.mock import patch
from accounts.models import StudentUser
from .views import upload_progress
from .models import DailyProgress


class DeltaR96(TransactionTestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user('delta96@example.test',password='test-only',email_verified=True)
        self.other=StudentUser.objects.create_user('delta96-other@example.test',password='test-only',email_verified=True)
        self.day=timezone.localdate().isoformat();self.factory=APIRequestFactory()
    def call(self,data=None,*,cursor=None,user=None):
        req=self.factory.get('/',{'version':'3',**({'cursor':cursor} if cursor else {})}) if data is None else self.factory.post('/',data,format='json')
        force_authenticate(req,user=user or self.user)
        with patch('campus_pulse.views._is_subscribed',return_value=True):response=upload_progress(req)
        self.assertEqual(response.status_code,200);return json.loads(response.content)
    def upsert(self,base,completed=1):
        return self.call({'version':3,'days':[{'date':self.day,'operation':'upsert','base_revision':base,'assigned':3,'completed':completed}]})['days'][0]
    def delete(self,base):
        return self.call({'version':3,'days':[{'date':self.day,'operation':'delete','base_revision':base}]})['days'][0]
    def test_cursor_isolation_delta_and_replay(self):
        first=self.call();self.assertTrue(first['reset']);self.assertEqual(first['days'],[])
        row=self.upsert(None)['current'];self.assertEqual(self.upsert(None)['current']['revision'],row['revision'])
        delta=self.call(cursor=first['cursor']);self.assertFalse(delta['reset']);self.assertEqual(delta['days'],[row])
        self.assertEqual(self.call(cursor=delta['cursor'])['days'],[])
        foreign=self.call(cursor=delta['cursor'],user=self.other);self.assertTrue(foreign['reset']);self.assertEqual(foreign['days'],[])
    def test_delete_fence_stale_and_explicit_restore(self):
        row=self.upsert(None)['current'];dead=self.delete(row['revision'])['current'];self.assertTrue(dead['deleted'])
        self.assertEqual(self.delete(row['revision'])['current']['revision'],dead['revision'])
        self.assertEqual(self.upsert(row['revision'],2)['state'],'conflict')
        legacy=self.call({'version':1,'days':[{'date':self.day,'assigned':3,'completed':3}]});self.assertEqual(legacy['accepted'],0)
        self.assertTrue(DailyProgress.objects.get(user=self.user).deleted_r96)
        restored=self.upsert(dead['revision'],2)['current'];self.assertFalse(restored['deleted'])
        self.assertEqual(self.call({'version':1,'days':[{'date':self.day,'assigned':3,'completed':3}]})['accepted'],0)
        self.assertEqual(DailyProgress.objects.get(user=self.user).completed,2)
    def test_aba_revision(self):
        first=self.upsert(None)['current'];second=self.upsert(first['revision'],2)['current'];third=self.upsert(second['revision'],1)['current']
        self.assertNotEqual(first['revision'],third['revision'])
        self.assertEqual(self.upsert(first['revision'],3)['state'],'conflict')
