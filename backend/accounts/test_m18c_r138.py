"""Native browser/session integration fixtures, run on migrated Django."""
import json
from unittest.mock import patch
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import StudentUser, AcademicRecord
from .student_web_r133 import _form_marker
from django.test import RequestFactory
from django.contrib.sessions.middleware import SessionMiddleware

@override_settings(DEBUG=True, CW_MANUAL_BACKUP_ONLY=False)
class BrowserRecoveryR138(TestCase):
    def setUp(self):
        self.a=StudentUser.objects.create_user('web-recover-a@example.test',email_verified=True)
        self.b=StudentUser.objects.create_user('web-recover-b@example.test',email_verified=True)
        self.client=Client(enforce_csrf_checks=True); self.client.force_login(self.a)
        self.allowed=patch('accounts.student_recovery_r138._authorized',return_value=True);self.allowed.start();self.addCleanup(self.allowed.stop)
        self.api=patch('cwic.access056.allowed',return_value=True);self.api.start();self.addCleanup(self.api.stop)
        self.throttle=patch('accounts.student_web_r133.UserRateThrottle.allow_request',return_value=True);self.throttle.start();self.addCleanup(self.throttle.stop)
        self.url=reverse('cw_student_recovery_sync_r138')
        self.page=reverse('cw_student_recovery_r138')
        self.client.get(self.page,secure=True)
        self.csrf=self.client.cookies['csrftoken'].value
        self.marker=self.marker_for(self.a)
    def marker_for(self,user):
        from django.utils.crypto import salted_hmac
        return salted_hmac('cw.student.web.form.r133',f'{self.client.session.session_key}:{user.pk}',algorithm='sha256').hexdigest()
    def call(self,action,**kw):
        return self.client.post(self.url,json.dumps({'action':action,'metadata_version':3,'consent':True,**kw}),content_type='application/json',secure=True,HTTP_ORIGIN='https://testserver',HTTP_X_CSRFTOKEN=self.csrf,HTTP_X_CW_ACCOUNT=self.marker)
    def test_session_gate_and_cache(self):
        r=self.call('status');self.assertEqual(r.status_code,200);self.assertIn('no-store',r['Cache-Control']);self.assertTrue(r.json()['authorized'])
        self.client.force_login(self.b);self.assertEqual(self.call('status').status_code,403)
    def test_csrf(self):
        r=self.client.post(self.url,'{}',content_type='application/json',secure=True,HTTP_X_CW_ACCOUNT=self.marker);self.assertEqual(r.status_code,403)
    def test_metadata_only_and_replay(self):
        at=timezone.now().isoformat();payload={'id':'c1','code':'M1','title':'Mechanics','units':3,'created_at':at,'updated_at':at,'is_deleted':False}
        c={'kind':'course','id':'c1','expected_revision':0,'expected_digest':None,'deleted':False,'payload':payload}
        r=self.call('push',changes=[c]);self.assertEqual(r.status_code,200);first=r.json()['results'][0];self.assertEqual(first['state'],'accepted')
        self.assertEqual(self.call('push',changes=[c]).json()['results'][0]['revision'],first['revision'])
        self.assertEqual(self.call('push',changes=[{**c,'payload':{**payload,'file_bytes':'x'}}]).status_code,400)
        pulled=self.call('pull').json();self.assertEqual(pulled['records'][0]['id'],'c1');self.assertEqual(AcademicRecord.objects.filter(user=self.b).count(),0)
    def test_denied_policy_and_invalid_fields(self):
        self.assertEqual(self.call('status',career=True).status_code,400)
        with patch('accounts.student_recovery_r138._authorized',return_value=False):self.assertEqual(self.call('pull').status_code,403)
    def test_manual_only_blocks_push(self):
        with override_settings(CW_MANUAL_BACKUP_ONLY=True):self.assertEqual(self.call('push',changes=[]).status_code,409)
