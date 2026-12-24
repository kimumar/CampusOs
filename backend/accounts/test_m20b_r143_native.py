"""Native browser/session fixtures for M20B, run with Django acceptance."""
from unittest.mock import patch
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from .models import StudentUser
from cwic.assistant_contract_r136 import Authority, ContractDenied, deterministic

@override_settings(DEBUG=True)
class LocalMaterialR143(TestCase):
    def setUp(self):
        self.a=StudentUser.objects.create_user('r143-a@example.test',email_verified=True)
        self.b=StudentUser.objects.create_user('r143-b@example.test',email_verified=True)
        for path,value in [('accounts.academic_workspace_r141.permits_feature_content',True),('accounts.student_web_r133.UserRateThrottle.allow_request',True)]:
            p=patch(path,return_value=value);p.start();self.addCleanup(p.stop)
    def test_own_scope_and_no_upload(self):
        c=Client();c.force_login(self.a);u=reverse('cw_student_materials_r143');r=c.get(u,secure=True)
        self.assertContains(r,'Save notes on this device');self.assertIn('no-store',r['Cache-Control']);a=r.context['material_scope']
        self.assertEqual(c.post(u,{'text':'not accepted'},secure=True).status_code,405)
        c.force_login(self.b);r=c.get(u,secure=True);self.assertNotEqual(r.context['material_scope'],a)
    def test_revocation_and_worklife(self):
        c=Client();c.force_login(self.a)
        with patch('accounts.academic_workspace_r141.permits_feature_content',side_effect=lambda u,f:f=='worklife'):
            self.assertNotContains(c.get(reverse('cw_student_materials_r143'),secure=True),'cw-material')
            self.assertContains(c.get(reverse('cw_student_material_section_r143',kwargs={'section':'worklife'}),secure=True),'https://worklife-tools.online/')
            a=Authority(str(self.a.pk),'r',frozenset({'smart_notes','study'}))
            with self.assertRaises(ContractDenied):deterministic('study.material.guidance',{},a,a,user=self.a)
