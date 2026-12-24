from django.test import TestCase, override_settings
from django.urls import reverse
from accounts.models import StudentUser, ReferralPartner, SubscriptionEmailPreference

class CampusWalk033Tests(TestCase):
    def test_referral_redirect_is_local_route_not_dead_flutter_port(self):
        partner=ReferralPartner.objects.create(name='Test',university='Test University',code='TESTTV')
        response=self.client.get('/r/TESTTV/')
        self.assertEqual(response.status_code,302)
        self.assertEqual(response['Location'],'/join/?ref=TESTTV')
        response=self.client.get(response['Location'])
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'TESTTV')

    def test_marketing_opt_in_is_false_by_default(self):
        user=StudentUser.objects.create_user(email='person@example.com',password='A-Very-Long-Test-Passphrase-932')
        preference=SubscriptionEmailPreference.objects.create(user=user)
        self.assertFalse(preference.opted_in)

    @override_settings(PAYSTACK_SECRET_KEY='')
    def test_checkout_requires_authentication(self):
        response=self.client.post('/billing/',{'plan':'monthly'})
        self.assertEqual(response.status_code,302)
        self.assertIn('/join/login/',response['Location'])

    def test_webhook_missing_signature_rejected(self):
        response=self.client.post('/billing/webhook/',data='{}',content_type='application/json')
        self.assertEqual(response.status_code,403)

    def test_invalid_partner_tracking_is_not_open_redirect(self):
        response=self.client.get('/r/NOTVALID/')
        self.assertEqual(response.status_code,404)

    def test_payment_return_cannot_verify_another_students_receipt(self):
        user=StudentUser.objects.create_user(email='anon@example.com',password='A-Very-Long-Test-Passphrase-932')
        self.client.force_login(user)
        response=self.client.get('/billing/return/?reference=someone-elses-ref')
        self.assertEqual(response.status_code,400)

    def test_invalid_partner_tracking_is_not_open_redirect(self):
        response=self.client.get('/r/NOTVALID/')
        self.assertEqual(response.status_code,404)

    def test_payment_return_cannot_verify_another_students_receipt(self):
        user=StudentUser.objects.create_user(email='anon@example.com',password='A-Very-Long-Test-Passphrase-932')
        self.client.force_login(user)
        response=self.client.get('/billing/return/?reference=someone-elses-ref')
        self.assertEqual(response.status_code,400)

    def test_invalid_partner_tracking_is_not_open_redirect(self):
        response=self.client.get('/r/NOTVALID/')
        self.assertEqual(response.status_code,404)

    def test_payment_return_cannot_verify_another_students_receipt(self):
        user=StudentUser.objects.create_user(email='anon@example.com',password='A-Very-Long-Test-Passphrase-932')
        self.client.force_login(user)
        response=self.client.get('/billing/return/?reference=someone-elses-ref')
        self.assertEqual(response.status_code,400)

    def test_invalid_partner_tracking_is_not_open_redirect(self):
        response=self.client.get('/r/NOTVALID/')
        self.assertEqual(response.status_code,404)

    def test_payment_return_cannot_verify_another_students_receipt(self):
        user=StudentUser.objects.create_user(email='anon@example.com',password='A-Very-Long-Test-Passphrase-932')
        self.client.force_login(user)
        response=self.client.get('/billing/return/?reference=someone-elses-ref')
        self.assertEqual(response.status_code,400)

    def test_invalid_partner_tracking_is_not_open_redirect(self):
        response=self.client.get('/r/NOTVALID/')
        self.assertEqual(response.status_code,404)

    def test_payment_return_cannot_verify_another_students_receipt(self):
        user=StudentUser.objects.create_user(email='anon@example.com',password='A-Very-Long-Test-Passphrase-932')
        self.client.force_login(user)
        response=self.client.get('/billing/return/?reference=someone-elses-ref')
        self.assertEqual(response.status_code,400)

    def test_resend_does_not_expose_email_without_session(self):
        response=self.client.post('/join/verify/resend/')
        self.assertEqual(response.status_code,302)
        self.assertIn('/join/',response['Location'])
