"""Isolated, synthetic browser acceptance. No provider contact or live data."""
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase, Client, override_settings
from django.utils import timezone
from django.contrib.sessions.models import Session
from accounts.models import StudentUser, SubscriptionPayment, CommerceReceiptM01
from accounts import student_web_r133 as web
from accounts import test_sponsorship_m05_runtime as sponsor_fixtures

@override_settings(DEBUG=True,ALLOWED_HOSTS=['testserver'],CW_TRUST_ENABLED=False,CW_OPPORTUNITIES_ENABLED=True)
class BrowserEntitlementR200(TestCase):
    def setUp(self):
        self.free=StudentUser.objects.create_user('r200-free@example.test',email_verified=True)
        self.life=StudentUser.objects.create_user('r200-life@example.test',email_verified=True,complimentary_lifetime=True)
        now=timezone.now();end=now+timedelta(days=2)
        self.paid=StudentUser.objects.create_user('r200-paid@example.test',email_verified=True,paid_until=end)
        p=SubscriptionPayment.objects.create(user=self.paid,plan='monthly',external_reference='r200-paid',amount_ngn=700,verified=True,verified_at=now,service_starts_at=now,service_ends_at=end)
        CommerceReceiptM01.objects.create(user=self.paid,payment=p,provider='paystack',reference='r200-paid',sandbox=False,amount_kobo=70000,expires_at=end)
        self.client=Client()
    def get(self,path):return self.client.get(path,secure=True)
    def witness(self):
        r=self.get('/app/entitlement-check/');self.assertEqual(r.status_code,200);self.assertIn('no-store',r['Cache-Control']);return r.json()
    def test_tier_gigs_and_owned_recovery(self):
        for user,paid in ((self.free,False),(self.paid,True),(self.life,True)):
            with self.subTest(user=user.email):
                self.client.force_login(user);self.assertEqual(self.get('/app/gigs/').status_code,200 if paid else 403)
                self.assertEqual(self.get('/app/recovery/').status_code,200)
                self.assertTrue(self.witness()['token']);self.client.logout()
    def test_downgrade_and_switch_change_witness(self):
        self.client.force_login(self.life);before=self.witness()
        StudentUser.objects.filter(pk=self.life.pk).update(complimentary_lifetime=False)
        self.assertNotEqual(before['token'],self.witness()['token']);self.assertEqual(self.get('/app/gigs/').status_code,403)
        self.client.logout();self.client.force_login(self.free);self.assertNotEqual(before['token'],self.witness()['token'])
    def test_backing_session_revoked_during_publication(self):
        self.client.force_login(self.life);key=self.client.session.session_key
        real=web._render
        def revoked(request,**data):
            response=real(request,**data);Session.objects.filter(session_key=key).delete();return response
        with patch.object(web,'_render',side_effect=revoked):r=self.get('/app/')
        self.assertEqual(r.status_code,403);self.assertIn('no-store',r['Cache-Control']);self.assertNotContains(r,'data-private-workspace',status_code=403)
    def test_downgrade_during_publication(self):
        self.client.force_login(self.life);real=web._render
        def downgraded(request,**data):
            r=real(request,**data);StudentUser.objects.filter(pk=self.life.pk).update(complimentary_lifetime=False);return r
        with patch.object(web,'_render',side_effect=downgraded):r=self.get('/app/gigs/')
        self.assertEqual(r.status_code,403);self.assertNotContains(r,'data-private-workspace',status_code=403)
    def test_cv_form_rejects_missing_account_marker(self):
        self.client.force_login(self.free);r=self.client.post('/cv/',{'action':'download','name':'Synthetic','target_role':'Student'},secure=True)
        self.assertEqual(r.status_code,403);self.assertNotEqual(r.get('Content-Type'),'application/pdf');self.assertIn('no-store',r['Cache-Control'])
    def test_no_private_bfcache_header(self):
        self.client.force_login(self.life)
        for path in ('/app/','/app/gigs/','/app/entitlement-check/','/cv/','/welcome/','/billing/'):
            with self.subTest(path=path):
                r=self.get(path);self.assertIn('no-store',r['Cache-Control'])

@override_settings(DEBUG=True,ALLOWED_HOSTS=['testserver'])
class FundedSponsorBrowserR200(sponsor_fixtures.SponsorshipRuntimeM05):
    @patch('accounts.sponsorship_m05.enabled',return_value=True)
    def test_sponsored_browser_downgrade(self,_):
        from accounts.sponsorship_m05 import fund,allocate,revoke_seat
        agreement=fund(self.owner,self.agreement.pk,self.line.pk,self.bank);seat=allocate(self.owner,agreement.pk,self.student.pk)
        c=Client();self.student.refresh_from_db();c.force_login(self.student)
        before=c.get('/app/entitlement-check/',secure=True);self.assertEqual(before.status_code,200)
        self.assertEqual(c.get('/app/gigs/',secure=True).status_code,200)
        revoke_seat(self.owner,seat.pk)
        self.assertEqual(c.get('/app/gigs/',secure=True).status_code,403)
        after=c.get('/app/entitlement-check/',secure=True);self.assertEqual(after.status_code,200);self.assertNotEqual(before.json()['token'],after.json()['token'])
