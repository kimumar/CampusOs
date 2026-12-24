"""Native HTTP, signing, entitlement, and session fixtures for M23B."""
import uuid
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import StudentUser
from cwic.assistant_contract_r136 import Authority,ContractDenied,deterministic

@override_settings(DEBUG=True)
class PlanningNativeR156(TestCase):
    def setUp(self):
        self.u=StudentUser.objects.create_user('m23b-a@example.invalid',email_verified=True)
        self.other=StudentUser.objects.create_user('m23b-b@example.invalid',email_verified=True)
        for path,val in [('accounts.academic_workspace_r141.permits_feature_content',True),('accounts.planning_web_r156.permits_feature_content',True),('accounts.student_web_r133.UserRateThrottle.allow_request',True),('accounts.planning_web_r156.decisions',{'paid_access':False}),('accounts.planning_web_r156.current',(0,{})),('accounts.assessment_guard_r147.active',False)]:
            p=patch(path,return_value=val);p.start();self.addCleanup(p.stop)
        self.client.force_login(self.u);self.url=reverse('cw_student_planning_r156')
    def form(self):
        page=self.client.get(self.url,secure=True);self.assertEqual(page.status_code,200)
        marker=page.context['form_marker'];info=self.client.get(self.url+'?context=1',secure=True).json()
        return {'csrfmiddlewaretoken':'fixture','account_marker':marker,'phase':'preview','mode':'assistant','operation':str(uuid.uuid4()),'witness':info['witness']}
    def test_real_signed_preview_and_account_fence(self):
        data=self.form()
        with patch('accounts.planning_web_r156.consume') as quota:
            r=self.client.post(self.url,data,secure=True);self.assertEqual(r.status_code,200);quota.assert_called_once()
            data.update(phase='confirm',token=r.json()['token']);self.assertTrue(self.client.post(self.url,data,secure=True).json()['confirmed']);self.assertEqual(quota.call_count,1)
            self.client.force_login(self.other);self.assertEqual(self.client.post(self.url,data,secure=True).status_code,403)
    def test_protection_and_stale_policy(self):
        data=self.form()
        with patch('accounts.planning_web_r156.current',return_value=(2,{})):
            self.assertEqual(self.client.post(self.url,data,secure=True).status_code,409)
        with patch('accounts.assessment_guard_r147.active',return_value=True):
            self.assertEqual(self.client.get(self.url+'?context=1',secure=True).status_code,403)
            a=Authority(str(self.u.pk),'r',frozenset({'study','academic_coach'}))
            with self.assertRaises(ContractDenied):deterministic('study.plan.preview',{'minutes':90},a,a,user=self.u)
