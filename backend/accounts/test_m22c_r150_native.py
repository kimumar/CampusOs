"""Native HTTP acceptance fixtures; portable tests do not prove ORM/browser runtime."""
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import StudentUser
from cwic.assistant_contract_r136 import Authority, ContractDenied, deterministic

@override_settings(DEBUG=True)
class ForecastNativeR150(TestCase):
    def setUp(self):
        self.u=StudentUser.objects.create_user('m22c-a@example.invalid',email_verified=True)
        self.other=StudentUser.objects.create_user('m22c-b@example.invalid',email_verified=True)
        for path,val in [('accounts.academic_workspace_r141.permits_feature_content',True),('accounts.revision_web_r146.permits_feature_content',True),('accounts.student_web_r133.UserRateThrottle.allow_request',True),('accounts.revision_web_r146.decisions',{'paid_access':False}),('accounts.revision_web_r146.current',(0,{'insight_history_days':14})),('accounts.assessment_guard_r147.active',False)]:
            p=patch(path,return_value=val);p.start();self.addCleanup(p.stop)
        self.client.force_login(self.u)
        self.url=reverse('cw_student_revision_section_r146',kwargs={'section':'mastery'})
        self.auth=Authority(str(self.u.pk),'test',frozenset({'academic_coach','academic_report'}))
    def test_policy_endpoint_current_account_and_paid(self):
        r=self.client.get(self.url+'?forecast_policy=1',secure=True)
        self.assertEqual(r.status_code,200);self.assertEqual(r.json(),{'account':str(self.u.pk),'history_days':14,'unlimited':False,'course_ids':[]});self.assertIn('no-store',r['Cache-Control'])
        self.assertContains(self.client.get(self.url,secure=True),'Evaluate recorded evidence')
        self.assertEqual(self.client.post(self.url,{'private':'text'},secure=True).status_code,405)
        with patch('accounts.revision_web_r146.decisions',return_value={'paid_access':True}):
            self.assertIsNone(self.client.get(self.url+'?forecast_policy=1',secure=True).json()['history_days'])
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url+'?forecast_policy=1',secure=True).json()['account'],str(self.other.pk))
    def test_current_assessment_and_feature_denial(self):
        with patch('accounts.assessment_guard_r147.active',return_value=True):
            self.assertEqual(self.client.get(self.url+'?forecast_policy=1',secure=True).status_code,403)
            with self.assertRaises(ContractDenied):deterministic('forecast.activity.read',{},self.auth,self.auth,user=self.u)
        with patch('accounts.academic_workspace_r141.permits_feature_content',side_effect=lambda u,f:f!='academic_report'):
            self.assertEqual(self.client.get(self.url+'?forecast_policy=1',secure=True).status_code,403)
            with self.assertRaises(ContractDenied):deterministic('forecast.retention.read',{},self.auth,self.auth,user=self.u)
