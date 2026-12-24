"""Native HTTP fixture; not a substitute for browser lifecycle acceptance."""
from unittest.mock import patch
from django.test import TestCase,Client,override_settings
from django.urls import reverse
from .models import StudentUser
from cwic.assistant_contract_r136 import Authority,ContractDenied,deterministic
@override_settings(DEBUG=True)
class RevisionR146(TestCase):
 def setUp(self):
  self.a=StudentUser.objects.create_user('r146-a@example.test',email_verified=True);self.b=StudentUser.objects.create_user('r146-b@example.test',email_verified=True)
  for path,val in [('accounts.academic_workspace_r141.permits_feature_content',True),('accounts.revision_web_r146.permits_feature_content',True),('accounts.student_web_r133.UserRateThrottle.allow_request',True),('accounts.revision_web_r146.decisions',{'paid_access':False}),('accounts.revision_web_r146.current',(0,{'insight_history_days':14}))]:
   p=patch(path,return_value=val);p.start();self.addCleanup(p.stop)
 def test_own_scope(self):
  c=Client();c.force_login(self.a);url=reverse('cw_student_revision_r146');r=c.get(url,secure=True);self.assertContains(r,'Smart Recall');self.assertContains(r,'14-day');self.assertIn('no-store',r['Cache-Control']);self.assertEqual(c.post(url,{'question':'private'},secure=True).status_code,405);scope=r.context['revision_scope'];c.force_login(self.b);self.assertNotEqual(c.get(url,secure=True).context['revision_scope'],scope)
 def test_revocation_and_plus(self):
  c=Client();c.force_login(self.a);url=reverse('cw_student_revision_section_r146',kwargs={'section':'mastery'});a=Authority(str(self.a.pk),'r',frozenset({'recall','academic_coach'}))
  with patch('accounts.academic_workspace_r141.permits_feature_content',side_effect=lambda u,f:f=='recall'):
   self.assertEqual(c.get(url,secure=True).status_code,403);
   with self.assertRaises(ContractDenied):deterministic('revision.mastery.read',{'limit':3},a,a,user=self.a)
  with patch('accounts.revision_web_r146.decisions',return_value={'paid_access':True}):self.assertNotContains(c.get(url,secure=True),'Explore Plus')
