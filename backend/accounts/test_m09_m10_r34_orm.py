"""Synthetic provider fixtures; native acceptance must run without real money."""
from unittest.mock import patch
from django.test import TestCase,override_settings
from .models import StudentUser,CampusBusinessSettings,ProviderPriceChangeM10
from .business_rules_m09 import defaults
from .business_m09 import publish_owner_configuration,current
from .provider_prices_m10 import reconcile_manual_catalogues,checkout_allowed
from .policy_invalidation_m09_r33 import revision

@override_settings(DEBUG=False,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True,CW_STUDENT_CASH_REFERRALS='disabled',CW_M13_PERSONAL_POLICY_ENABLED=False)
class JointPolicyReadbackR34(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('r34-owner@example.test','Synthetic-R34-Test!')
        CampusBusinessSettings.current()
        self.matches={'google':True,'paystack':False};self.seq=0
        self.providers=patch('accounts.provider_prices_m10.configured_catalogues',return_value={'google','paystack'});self.providers.start();self.addCleanup(self.providers.stop)
        self.read=patch('accounts.provider_prices_m10._read_catalogue',side_effect=self.observe);self.read.start();self.addCleanup(self.read.stop)
    def observe(self,name,config):
        self.seq+=1
        return {'provider':name,'matches':self.matches[name],'monthly_kobo':70000 if self.matches[name] else 100000,'intro_kobo':30000,'snapshot_sha256':f'{self.seq:064x}'}
    def publish(self,config=None):
        old,_=current()
        return publish_owner_configuration(self.owner,config or defaults(),'Synthetic joint policy',old.pk if old else 0)
    def test_independent_reward_publication_during_provider_mismatch(self):
        old=self.publish();reconcile_manual_catalogues();self.assertFalse(checkout_allowed('google'))
        cfg=defaults();cfg['minimum_payout_kobo']=120000
        new=self.publish(cfg);self.assertNotEqual(old.pk,new.pk);self.assertEqual(current()[1]['minimum_payout_kobo'],120000)
        self.assertFalse(checkout_allowed('google'));reconcile_manual_catalogues();self.assertFalse(checkout_allowed('paystack'))
        self.matches['paystack']=True;reconcile_manual_catalogues();self.assertTrue(checkout_allowed('google',70000))
        self.assertTrue(checkout_allowed('paystack',70000));self.assertFalse(checkout_allowed('paystack',100000))
        token=revision();reconcile_manual_catalogues();self.assertEqual(token,revision())
        self.matches['google']=False;reconcile_manual_catalogues();self.assertNotEqual(token,revision());self.assertFalse(checkout_allowed('paystack'))
    def test_single_provider_and_fresh_readback(self):
        with patch('accounts.provider_prices_m10.configured_catalogues',return_value={'google'}):
            row=self.publish();self.assertFalse(checkout_allowed('google'))
            reconcile_manual_catalogues();self.assertTrue(checkout_allowed('google',70000))
            self.assertEqual(list(ProviderPriceChangeM10.objects.filter(policy=row).values_list('provider',flat=True)),['google'])
