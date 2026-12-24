from datetime import timedelta
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIRequestFactory,force_authenticate
from accounts.models import StudentUser,StudentProfile,InfrastructureObservationR96,ProviderCreditMonthR94
from accounts.views import profile
from accounts.infra_budget_r96 import observe_budget,observe_provider,current_budget
from accounts.provider_credit_r94 import reserve,CreditDenied
from accounts.provider_credit_rules_r94 import window


class ProfileCASR96(TransactionTestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user('profile-r96@example.test',password='test-only-password',email_verified=True)
        self.other=StudentUser.objects.create_user('other-r96@example.test',password='test-only-password',email_verified=True)
        self.factory=APIRequestFactory()
    def call(self,user,data=None):
        url='/api/v1/auth/profile/?sync_version=3'
        req=self.factory.get(url) if data is None else self.factory.patch(url,data,format='json')
        force_authenticate(req,user=user)
        response=profile(req)
        self.assertEqual(response['Cache-Control'],'private, no-store')
        return response.data
    def payload(self,name,base):
        return dict(preferred_name=name,institution_type='',institution='',department='',level='',base_revision=base)
    def test_stale_cross_account_and_retry(self):
        initial=self.call(self.user)['revision']; foreign=self.call(self.other)['revision']
        self.assertNotEqual(initial,foreign)
        self.assertEqual(self.call(self.user,self.payload('wrong',foreign))['state'],'conflict')
        new=self.call(self.user,self.payload('new',initial));self.assertEqual(new['state'],'accepted')
        self.assertNotEqual(new['revision'],initial)
        self.assertEqual(self.call(self.user,self.payload('new',initial))['revision'],new['revision'])
        self.assertEqual(self.call(self.user,self.payload('stale',initial))['state'],'conflict')
        self.assertEqual(self.call(self.user)['preferred_name'],'new')
        self.assertEqual(self.call(self.other)['preferred_name'],'')
    def test_managed_profile_rejects_legacy_text_but_allows_privacy(self):
        base=self.call(self.user)["revision"]
        self.call(self.user,self.payload("managed",base))
        request=self.factory.patch("/",{"preferred_name":"stale"},format="json")
        force_authenticate(request,user=self.user)
        self.assertEqual(profile(request).status_code,409)
        request=self.factory.patch("/",{"pulse_opt_in":True},format="json")
        force_authenticate(request,user=self.user)
        self.assertEqual(profile(request).status_code,200)
        self.assertEqual(self.call(self.user)["preferred_name"],"managed")
        self.assertTrue(self.call(self.user)["pulse_opt_in"])
    def test_privacy_change_invalidates_stale_snapshot(self):
        initial=self.call(self.user)['revision']
        StudentProfile.objects.filter(user=self.user).update(pulse_opt_in=True)
        self.assertEqual(self.call(self.user,self.payload('stale',initial))['state'],'conflict')
        self.assertTrue(self.call(self.user)['pulse_opt_in'])


class BudgetR96(TransactionTestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser(email='budget-r96@example.test',password='test-only-password')
        self.month,_=window(timezone.now())
        self.allowance=ProviderCreditMonthR94.objects.create(provider='tavily',month=self.month,daily_limit=3,monthly_limit=5,
            zero_charge=True,enabled=True,evidence='test allowance reference',approved_by=self.owner)
    def budget(self,actual=0,committed=0,reserved=0,projected=0):
        return observe_budget(self.owner,actual=actual,committed=committed,reserved=reserved,projected=projected,evidence='test invoice reference')
    def observation(self,remaining=5,hard_cap=True):
        return observe_provider(self.owner,provider='tavily',remaining=remaining,hard_cap=hard_cap,evidence='test external provider reference')
    def test_fail_closed_unknown_stale_and_over_cap(self):
        with self.assertRaises(CreditDenied):reserve('tavily')
        self.budget();self.observation();reserve('tavily')
        self.budget(actual=400000,committed=100001)
        self.assertFalse(current_budget()['admission_allowed'])
        with self.assertRaises(CreditDenied):reserve('tavily')
        self.budget();InfrastructureObservationR96.objects.all().update(observed_at=timezone.now()-timedelta(days=2))
        with self.assertRaises(CreditDenied):reserve('tavily')
    def test_external_reconciliation_never_restores_attempts(self):
        self.budget();self.observation();reserve('tavily')
        self.observation(remaining=1);self.observation(remaining=5)
        self.allowance.refresh_from_db();self.assertEqual(self.allowance.monthly_limit,2)
        reserve('tavily')
        with self.assertRaises(CreditDenied):reserve('tavily')
        self.allowance.refresh_from_db();self.assertEqual(self.allowance.consumed,2)
    def test_no_hard_cap_revokes(self):
        self.budget();self.observation(hard_cap=False);self.observation(hard_cap=True)
        with self.assertRaises(CreditDenied):reserve('tavily')
