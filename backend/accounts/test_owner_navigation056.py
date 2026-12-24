from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse, resolve
from django.conf import settings
from accounts.owner_navigation056 import available

@override_settings(CW_OWNER_MFA_REQUIRED=False)
class OwnerNavigation056(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner=get_user_model().objects.create_user(email='owner056@example.test',password='SyntheticOnly!056',email_verified=True,is_staff=True,is_superuser=True)
        cls.student=get_user_model().objects.create_user(email='student056@example.test',password='SyntheticOnly!056',email_verified=True)
        cls.staff=get_user_model().objects.create_user(email='staff056@example.test',password='SyntheticOnly!056',email_verified=True,is_staff=True)
    def test_directory_and_route_resolution(self):
        self.client.force_login(self.owner)
        res=self.client.get(reverse('cw_owner_directory056'))
        self.assertEqual(res.status_code,200); self.assertIn('no-store',res['Cache-Control'])
        for b in available(settings.CWIC_CANDIDATE_ENABLED,False,settings.CW_TRUST_ENABLED):
            url=reverse(b.route,args=b.args); self.assertTrue(resolve(url)); self.assertContains(res,url)
        res=self.client.get(reverse('cw_owner_directory056'),{'q':'<script>'})
        self.assertContains(res,'No matching boards');self.assertNotContains(res,'<script>')
    def test_denied_direct_routes(self):
        urls=[reverse('cw_owner_directory056'),reverse('cw_owner_domain056',args=['growth']),reverse('cw_owner_domain056',args=['release_gate'])]
        if settings.CWIC_CANDIDATE_ENABLED: urls += [reverse('cw_owner_sources056'),reverse('cw_owner_domain056',args=['academic'])]
        for user in (self.student,self.staff):
            self.client.force_login(user)
            for url in urls: self.assertIn(self.client.get(url).status_code,(302,403))
        self.client.logout()
        for url in urls: self.assertEqual(self.client.get(url).status_code,302)
    def test_read_only_boards_and_unknown_key(self):
        self.client.force_login(self.owner)
        keys=['growth','release_gate']+(['academic','opportunities','events','resources','knowledge'] if settings.CWIC_CANDIDATE_ENABLED else [])
        for key in keys:
            url=reverse('cw_owner_domain056',args=[key]); res=self.client.get(url)
            self.assertEqual(res.status_code,200,key);self.assertContains(res,'Snapshot requested');self.assertEqual(self.client.post(url).status_code,405)
        self.assertEqual(self.client.get(reverse('cw_owner_domain056',args=['unknown'])).status_code,404)
        if settings.CWIC_CANDIDATE_ENABLED:
            self.assertEqual(self.client.get(reverse('cw_owner_sources056')).status_code,200)
            self.assertIn('scope',self.client.get(reverse('cw_owner_source_json')).json())
    def test_admin_return_links(self):
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse('admin:accounts_studentuser_changelist')),reverse('cw_owner_directory056'))
