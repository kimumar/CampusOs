"""Native acceptance: real owner authorization, ORM and report isolation."""
import json
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from django.db import connection
from accounts.models import StudentUser
from accounts.executive_read_r175 import investigate, READERS
from accounts.executive_rules_r175 import TOOLS, Denied
from cwic.models import DomainEvent
from unittest.mock import patch

@override_settings(CWIC_CANDIDATE_ENABLED=True,CW_OWNER_MFA_REQUIRED=False,CW_TRUST_ENABLED=False)
class ExecutiveNative(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='owner-r175@example.test',password='ExamplePass123!')
        self.student=StudentUser.objects.create_user(email='private-student-r175@example.test',password='ExamplePass123!',email_verified=True)
        self.url=reverse('cw_owner_executive_r175')
    def test_owner_only(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url,{'tool':'finance','format':'json'}).status_code,403)
        with self.assertRaises(PermissionError):investigate(self.student,{'tool':'finance'})
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(self.url,{'tool':'finance'}).status_code,405)
        self.assertEqual(self.client.get(self.url+'?tool=finance&tool=release').status_code,400)
        self.assertEqual(self.client.get(self.url,{'tool':'sql','format':'json'}).status_code,400)
    def test_real_catalogue_and_all_reports(self):
        self.client.force_login(self.owner)
        before=DomainEvent.objects.count()
        for key in TOOLS:
            with self.subTest(tool=key):
                report=investigate(self.owner,{'tool':key})
                self.assertIn(report['state'],('recorded','partial','scenario','measured'))
                self.assertFalse(report['mutation']);self.assertEqual(report['inference_calls'],0)
                self.assertNotIn(self.student.email,json.dumps(report));self.assertNotIn(str(self.student.pk),json.dumps(report))
        self.assertEqual(DomainEvent.objects.count(),before)
        self.assertEqual(self.client.get(self.url,{'tool':'knowledge','format':'json'}).status_code,200)
        self.assertIn('no-store',self.client.get(self.url,{'tool':'knowledge'}).headers['Cache-Control'])
    @override_settings(CW_OWNER_MFA_REQUIRED=True)
    def test_mfa_and_revocation(self):
        with self.assertRaises(PermissionError):investigate(self.owner,{'tool':'knowledge'},mfa_check=lambda:False)
        with self.assertRaises(PermissionError):investigate(self.owner,{'tool':'knowledge'},mfa_check=None)
    def test_read_only_adapter_write_refused(self):
        def bad(req,now):
            StudentUser.objects.filter(pk=self.student.pk).update(first_name='illegal')
            return {},(),'recorded'
        with patch.dict(READERS,{'knowledge':bad}):
            self.assertEqual(investigate(self.owner,{'tool':'knowledge'})['state'],'unavailable')
        self.student.refresh_from_db();self.assertNotEqual(self.student.first_name,'illegal')
    def test_nonempty_ad_records_and_private_payload(self):
        from accounts import campaigns_r64 as c, campaign_delivery_r65 as d
        cid='a'*32;now=timezone.now()
        c.append('campaign',cid,{'state':'draft','partner':str(self.student.pk),'title':'private-test-creative','terms':{'kind':'event','placement':'events','amount_kobo':700000},'starts_at':now.isoformat(),'ends_at':(now+timedelta(days=5)).isoformat()},self.owner)
        for k in range(5):
            DomainEvent.objects.create(key='r175-served-'+str(k),kind=d.SERVED,payload={'campaign':cid,'placement':'home','reach_key':str(k),'selected_institution':1,'private':self.student.email})
        DomainEvent.objects.create(key='r175-viewed',kind=d.VIEWED,payload={'campaign':cid})
        report=investigate(self.owner,{'tool':'commercial','campaign':cid});self.assertIn(report['state'],('recorded','partial'))
        campaign=report['data']['campaigns'][0];self.assertEqual(campaign['metrics']['served_count'],5);self.assertEqual(campaign['metrics']['viewed_count'],1);self.assertEqual(campaign['metrics']['reach_measured'],5);self.assertFalse(campaign['funded'])
        self.assertNotIn(self.student.email,json.dumps(report));self.assertNotIn(str(self.student.pk),json.dumps(report));self.assertNotIn('private-test-creative',json.dumps(report))
