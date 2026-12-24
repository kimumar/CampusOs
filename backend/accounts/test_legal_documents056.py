from django.apps import apps
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from cwic.models import Department, PaymentReversal055k, OpportunitySource


class CwicModelRegistry056Tests(SimpleTestCase):
    @override_settings(CWIC_CANDIDATE_ENABLED=False)
    def test_cwic_models_remain_registered_when_optional_api_is_disabled(self):
        self.assertTrue(apps.is_installed("cwic"))
        self.assertEqual(Department._meta.app_label, "cwic")
        self.assertEqual(PaymentReversal055k._meta.app_label, "cwic")
        self.assertEqual(OpportunitySource._meta.app_label, "cwic")


class PublicLegalDocument056Tests(TestCase):
    def test_published_policy_overrides_default_but_draft_does_not(self):
        from django.utils import timezone
        from cwic.models import PolicyDocument
        PolicyDocument.objects.create(key="privacy", version=1, title="Published privacy fixture", body="Published text fixture", published_at=timezone.now())
        PolicyDocument.objects.create(key="privacy", version=2, title="Unpublished privacy fixture", body="Draft text fixture")
        response = self.client.get(reverse("cw_privacy_policy"))
        self.assertContains(response, "Published text fixture")
        self.assertNotContains(response, "Draft text fixture")

    def test_privacy_policy_is_public_and_contains_data_handling_summary(self):
        response = self.client.get(reverse("cw_privacy_policy"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Privacy Policy")
        self.assertContains(response, "private note text")
        self.assertContains(response, "campusos.support@gmail.com")
        self.assertContains(response, "Oladele Umar Adisa")
        self.assertContains(response, "Oremeji Street, Bolaji, Ayobo, Lagos State, 100278, Nigeria")
        self.assertEqual(response["X-Frame-Options"], "DENY")

    def test_terms_are_public_and_show_current_monthly_price(self):
        response = self.client.get(reverse("cw_terms_of_service"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Terms of Service")
        self.assertContains(response, "Subsequent monthly price: ₦700")
        self.assertContains(response, "manual renewal")
        self.assertContains(response, "Oladele Umar Adisa")
        self.assertContains(response, "Oremeji Street, Bolaji, Ayobo, Lagos State, 100278, Nigeria")

    def test_legal_pages_reject_non_get_requests(self):
        self.assertEqual(self.client.post(reverse("cw_privacy_policy")).status_code, 405)
        self.assertEqual(self.client.post(reverse("cw_terms_of_service")).status_code, 405)

    def test_account_deletion_public_instructions(self):
        response = self.client.get(reverse("cw_account_deletion"))
        self.assertContains(response, "Campus Walk account deletion")
        self.assertContains(response, "campusos.support@gmail.com")
        self.assertContains(response, "does not immediately delete")
        self.assertEqual(self.client.post(reverse("cw_account_deletion")).status_code, 405)
