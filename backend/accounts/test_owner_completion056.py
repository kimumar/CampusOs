from datetime import timedelta
from django.contrib.auth import get_user_model
from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from accounts.models import SubscriptionPayment,SupportTicket
from accounts.owner_navigation056 import available

@override_settings(CW_OWNER_MFA_REQUIRED=False)
class OwnerCompletion056(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner=get_user_model().objects.create_user(email='owner-closure@example.test',password='Synthetic!056only',email_verified=True,is_staff=True,is_superuser=True)
        cls.student=get_user_model().objects.create_user(email='student-closure@example.test',password='Synthetic!056only',email_verified=True)
    def setUp(self):self.client.force_login(self.owner)
    def test_all_domain_views(self):
        for b in available(settings.CWIC_CANDIDATE_ENABLED,False,settings.CW_TRUST_ENABLED):
            if b.route!='cw_owner_domain056':continue
            with self.subTest(board=b.key):
                url=reverse(b.route,args=b.args);res=self.client.get(url,{'window':'7','theme':'light'})
                self.assertEqual(res.status_code,200);self.assertContains(res,'Last 7 days');self.assertIn('no-store',res['Cache-Control']);self.assertEqual(self.client.post(url).status_code,405)
    def test_support_window_drill(self):
        old=SupportTicket.objects.create(user=self.student,category='general',message='private synthetic content',is_resolved=False)
        SupportTicket.objects.filter(pk=old.pk).update(created_at=timezone.now()-timedelta(days=20))
        SupportTicket.objects.create(user=self.student,category='general',message='private synthetic content',is_resolved=True)
        res=self.client.get(reverse('cw_owner_domain056',args=['support']),{'window':'7','status':'resolved'})
        self.assertEqual(res.status_code,200);self.assertEqual(res.context['status056'],'resolved');self.assertEqual(sum(x['count'] for x in res.context['chart056']),1);self.assertNotContains(res,'private synthetic content')
    def test_scope_and_links(self):
        if not settings.CWIC_CANDIDATE_ENABLED:self.skipTest('Optional CWIC app disabled')
        from cwic.models import University
        University.objects.create(code='test-one',name='Synthetic one');University.objects.create(code='test-two',name='Synthetic two')
        res=self.client.get(reverse('cw_owner_domain056',args=['registry']),{'university':'test-one','window':'7'})
        self.assertEqual(res.status_code,200);self.assertEqual(res.context['metrics056'][0]['value'],1);self.assertContains(res,'university=test-one')
        self.assertEqual(self.client.get(reverse('cw_owner_domain056',args=['registry']),{'university':'missing'}).status_code,404)
    def test_students_denied(self):
        self.client.force_login(self.student)
        self.assertIn(self.client.get(reverse('cw_owner_domain056',args=['accounts']),{'window':'all'}).status_code,(302,403))
