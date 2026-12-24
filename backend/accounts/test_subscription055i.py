from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,override_settings
from django.utils import timezone
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient
from .models import StudentUser,CampusBusinessSettings,SubscriptionPolicyRevision,SubscriptionPayment
from .subscription055i import apply_policy,values,status
from .pulse_access import eligible_users,is_eligible
from .trial_activation055e import activate_verified
from .subscription_service import verify_recorded_payment
from cwic.subscription_rules055i import APPROVED

class SubscriptionIntegration055i(TestCase):
    def setUp(self):
        self.now=timezone.now()
        self.user=StudentUser.objects.create_user(email='subscription055i@example.test',password='Test!055i-pass',email_verified=True)
        self.owner=StudentUser.objects.create_superuser(email='owner055i@example.test',password='Test!055i-owner')
        self.config=CampusBusinessSettings.current()
    def test_prospective_policy_and_stale_preview(self):
        self.user.trial_started_at=self.now;self.user.trial_expires_at=self.now+timedelta(days=2);self.user.save()
        self.config.quarterly_price_ngn=2700;self.config.offline_hours=24;self.config.save()
        before=values(self.config);row=apply_policy(self.owner,APPROVED,before,'Approved policy rollout')
        self.assertEqual(row.before,before);self.assertEqual(row.after,APPROVED)
        self.user.refresh_from_db();self.assertEqual(self.user.trial_expires_at,self.now+timedelta(days=2))
        with self.assertRaises(ValidationError):apply_policy(self.owner,APPROVED,before,'Stale')
        self.assertEqual(SubscriptionPolicyRevision.objects.count(),1)
        with self.assertRaises(PermissionError):apply_policy(self.user,APPROVED,APPROVED,'Not owner')
    def test_pulse_legacy_duration_and_future_trial(self):
        self.user.trial_started_at=self.now-timedelta(days=4);self.user.trial_duration_days=5;self.user.save()
        self.assertTrue(is_eligible(self.user));self.assertTrue(eligible_users().filter(pk=self.user.pk).exists())
        self.user.trial_started_at=self.now+timedelta(days=1);self.user.trial_expires_at=self.now+timedelta(days=4);self.user.save()
        self.assertTrue(is_eligible(self.user));self.assertTrue(eligible_users().filter(pk=self.user.pk).exists())
    def test_pulse_queryset_matches_policy_at_legacy_trial_boundaries(self):
        now=self.now
        cases=[
            ('no-trial',{},False),
            ('legacy-active',{'trial_started_at':now-timedelta(days=4),'trial_duration_days':5},True),
            ('legacy-boundary',{'trial_started_at':now-timedelta(days=5),'trial_duration_days':5},False),
            ('legacy-microsecond',{'trial_started_at':now-timedelta(days=5)+timedelta(microseconds=1),'trial_duration_days':5},True),
            ('legacy-long',{'trial_started_at':now-timedelta(days=300),'trial_duration_days':365},True),
            ('legacy-zero',{'trial_started_at':now,'trial_duration_days':0},False),
            ('future-start',{'trial_started_at':now+timedelta(days=1),'trial_duration_days':5},False),
            ('explicit-expired',{'trial_started_at':now-timedelta(days=1),'trial_duration_days':5,'trial_expires_at':now},False),
            ('explicit-future',{'trial_started_at':now-timedelta(days=5),'trial_duration_days':1,'trial_expires_at':now+timedelta(seconds=1)},True),
            ('explicit-no-start',{'trial_expires_at':now+timedelta(seconds=1)},True),
            ('paid',{'paid_until':now+timedelta(seconds=1)},True),
            ('paid-boundary',{'paid_until':now},False),
            ('courtesy',{'complimentary_until':now+timedelta(seconds=1)},True),
            ('lifetime',{'complimentary_lifetime':True},True),
            ('inactive',{'complimentary_lifetime':True,'is_active':False},False),
        ]
        rows=[]
        for name,fields,expected in cases:
            user=StudentUser.objects.create_user(email=f'pulse-nd-{name}@example.test',email_verified=True,**fields)
            rows.append((name,user,expected))
        with patch('accounts.pulse_access.timezone.now',return_value=now):
            ids=set(eligible_users().filter(pk__in=[u.pk for _,u,_ in rows]).values_list('pk',flat=True))
            for name,user,legacy_expected in rows:
                # M24 superseded historical subscription-only Pulse access.
                expected=user.is_active and user.email_verified
                with self.subTest(name=name):
                    self.assertEqual(is_eligible(user),expected)
                    self.assertEqual(user.pk in ids,expected)
    def test_payment_history_is_account_scoped(self):
        other=StudentUser.objects.create_user(email='other055i@example.test',email_verified=True)
        for u,ref in ((self.user,'mine055i'),(other,'other055i')):SubscriptionPayment.objects.create(user=u,plan='monthly',amount_ngn=1000,external_reference=ref)
        api=APIClient();api.force_authenticate(user=self.user)
        response=api.get('/api/v1/auth/subscription/')
        self.assertEqual(response.status_code,200);self.assertEqual(len(response.data['payments']),1)
        self.assertNotIn('external_reference',response.data['payments'][0]);self.assertEqual(response.data['state'],'no_trial')
        self.assertFalse(response.data['features']['gigs']);self.assertTrue(response.data['features']['connect'])
        directives={x.strip().lower() for x in response['Cache-Control'].split(',')}
        self.assertTrue({'private','no-store','max-age=0'} <= directives)
        self.assertNotIn('public',directives)
        self.assertEqual(response['Pragma'],'no-cache')
        vary={x.strip().lower() for x in response['Vary'].split(',')}
        self.assertTrue({'authorization','cookie'} <= vary)
    @override_settings(CWIC_CANDIDATE_ENABLED=False)
    def test_verified_old_quote_and_idempotent_renewal(self):
        payment=SubscriptionPayment.objects.create(user=self.user,plan='quarterly',amount_ngn=2700,quoted_amount_ngn=2700,external_reference='legacy-quote055i')
        self.config.quarterly_price_ngn=3000;self.config.save(update_fields=['quarterly_price_ngn'])
        verify_recorded_payment(payment.pk,provider_confirmed=True);self.user.refresh_from_db();expiry=self.user.paid_until
        verify_recorded_payment(payment.pk,provider_confirmed=True);self.user.refresh_from_db();self.assertEqual(self.user.paid_until,expiry)
        self.assertGreater(expiry,self.now+timedelta(days=80))
    def test_lifetime_and_paid_verification_no_trial(self):
        for lifetime in (True,False):
            user=StudentUser.objects.create_user(email=f'prior-{lifetime}@example.test',complimentary_lifetime=lifetime,paid_until=None if lifetime else self.now+timedelta(days=5))
            user=activate_verified(user);self.assertIsNone(user.trial_started_at);self.assertTrue(user.has_academic_access)
    @override_settings(CW_SUBSCRIPTION_EXTERNAL_CHECKOUT=True,CAMPUS_WALK_PUBLIC_URL='https://example.test',PAYSTACK_SECRET_KEY='synthetic-no-network')
    def test_lifetime_no_billing_and_passwordless_no_web_link(self):
        self.user.complimentary_lifetime=True;self.user.save()
        self.assertIsNone(status(self.user,self.config)['billing_url'])
        self.user.complimentary_lifetime=False;self.user.set_unusable_password();self.user.save()
        self.assertIsNone(status(self.user,self.config)['billing_url'])
    @override_settings(PAYSTACK_SECRET_KEY='synthetic-no-network',CW_SUBSCRIPTION_STRICT=True,DEBUG=True)
    def test_stale_browser_quote_no_payment_created(self):
        self.client.force_login(self.user)
        response=self.client.get('/billing/');quote=response.context['quote']
        self.config.monthly_intro_price_ngn+=100;self.config.save(update_fields=['monthly_intro_price_ngn'])
        with patch('accounts.web_portal.initialize') as provider:
            response=self.client.post('/billing/',{'plan':'monthly','quote':quote},secure=True)
            provider.assert_not_called();self.assertContains(response,'price has changed');self.assertFalse(SubscriptionPayment.objects.filter(user=self.user).exists())
    @override_settings(CW_TRUST_ENABLED=True,CW_TRUST_DISTRIBUTION='compat-online')
    def test_compat_online_has_no_offline_allowance(self):
        self.config.offline_hours=48
        self.assertEqual(status(self.user,self.config)['offline_hours'],0)
