from django.test import TestCase, override_settings
from django.urls import reverse
from django.contrib.auth import get_user_model
from .models import ReferralPartner, PartnerReferralCode
from .launch_views import stores
from .partner_access import invite_url

class Release034JourneyTests(TestCase):
    def test_site_home_has_registration_and_store_placeholders(self):
        page=self.client.get('/')
        self.assertEqual(page.status_code,200)
        self.assertContains(page,'Create free student account')
        self.assertContains(page,'Coming soon')
    def test_non_official_store_url_rejected(self):
        with override_settings(CAMPUS_WALK_GOOGLE_PLAY_URL='https://evil.example/app',CAMPUS_WALK_APP_STORE_URL='https://evil.example/app'):
            self.assertEqual(stores(),{'android':'','ios':''})
    def test_referral_path_leads_to_registration_first(self):
        ReferralPartner.objects.create(code='LASUTV',name='LASU TV',university='Lagos State University')
        response=self.client.get('/r/LASUTV/')
        self.assertEqual(response.status_code,302)
        self.assertIn('/join/?ref=LASUTV',response['Location'])
    def test_partner_invite_requires_valid_token(self):
        response=self.client.get('/partners/activate/invalid/invalid/')
        self.assertEqual(response.status_code,400)
    def test_owner_launch_readiness_not_public(self):
        r=self.client.get('/control/health/')
        self.assertEqual(r.status_code,302)

    def test_landing_retains_custom_referral_alias(self):
        partner=ReferralPartner.objects.create(code='CWTEST',name='Test TV',university='Test University')
        PartnerReferralCode.objects.create(partner=partner,code='CWALIAS')
        response=self.client.get('/?ref=CWALIAS')
        self.assertContains(response,'?ref=CWALIAS')
