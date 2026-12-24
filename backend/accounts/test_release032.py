from django.test import TestCase, override_settings
from django.urls import reverse
from .models import StudentUser, ReferralPartner, ReferralLinkVisit, ReferralAttribution, ReferralReward, SubscriptionPayment
from .subscription_service import verify_recorded_payment


@override_settings(FRONTEND_URL="https://campuswalk.example")
class ReferralTracking032Tests(TestCase):
    def setUp(self):
        self.partner = ReferralPartner.objects.create(name="Test TV", university="Campus Z")
        self.student = StudentUser.objects.create_user(email="student32@example.com", password="GoodLongPassword#32", email_verified=True)
        ReferralAttribution.objects.create(user=self.student, partner=self.partner)

    def test_partner_code_auto_generated_and_stable(self):
        self.assertTrue(self.partner.code.startswith("CW"))
        code = self.partner.code
        self.partner.name = "Updated TV"
        self.partner.save()
        self.assertEqual(self.partner.code, code)

    def test_referral_link_counts_one_browser_once(self):
        url = reverse("referral_redirect", args=[self.partner.code])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(ReferralLinkVisit.objects.filter(partner=self.partner).count(), 1)

    def test_custom_alias_kept_in_redirect_but_credited_to_partner(self):
        from .models import PartnerReferralCode
        PartnerReferralCode.objects.create(code="ALIAS32", partner=self.partner)
        response = self.client.get("/r/ALIAS32/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("ref=ALIAS32", response["Location"])
        self.assertEqual(ReferralLinkVisit.objects.filter(partner=self.partner).count(), 1)

    def test_partner_cannot_view_other_analytics(self):
        owner = StudentUser.objects.create_user(email="owner32@example.com", password="GoodLongPassword#32")
        self.partner.owner_user = owner
        self.partner.save()
        other = ReferralPartner.objects.create(name="Another TV", university="Campus Q")
        self.client.force_login(owner)
        result = self.client.get('/partners/analytics/?partner=' + str(other.pk))
        self.assertEqual(result.status_code, 200)
        self.assertContains(result, 'Campus Z')
        self.assertNotContains(result, 'Campus Q')

    def test_quarterly_once_monthly_independent(self):
        for i, plan in enumerate(['quarterly', 'quarterly', 'monthly', 'monthly', 'monthly', 'monthly']):
            p = SubscriptionPayment.objects.create(user=self.student, plan=plan,
                      amount_ngn=2700 if plan == 'quarterly' else 700, external_reference=f't32-{i}')
            verify_recorded_payment(p.pk)
        values = list(ReferralReward.objects.filter(user=self.student).order_by('payment__verified_at','payment__pk').values_list('amount_ngn', flat=True))
        self.assertEqual(values, [600, 300, 200, 100])
