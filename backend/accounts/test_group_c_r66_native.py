from datetime import timedelta
from unittest.mock import patch
from django.test import override_settings
from django.utils import timezone
from cwic.models import DomainEvent,JournalLine
from .test_group_c_r65_native import DirectCampaignNative
from . import campaign_finance_r65 as finance,campaign_checkout_r66 as checkout,campaigns_r64 as svc

@override_settings(CW_COMMERCIAL_PAYSTACK_CHECKOUT_ENABLED=True,CW_PAYSTACK_LIVE_CHECKOUT=True,CW_SUBSCRIPTION_PROVIDER_ONLY=True,PAYSTACK_SECRET_KEY='sk_live_synthetic_fixture_not_a_secret')
class GroupC66Direct(DirectCampaignNative):
    def setUp(self):
        super().setUp()
        # Synthetic isolated accounting fixtures only; real gate tested separately in R75.
        for target in ('accounts.group_f_r75.activation_ready','accounts.group_f_r75.privacy_ready'):
            stub=patch(target,return_value=True);stub.start();self.addCleanup(stub.stop)
    def approve(self):
        return svc.review_campaign(self.owner,self.cid,self.c.pk,'approve',reason='Independent reviewed contract',contract_digest=self.digest)
    def test_tax_and_cost(self):
        self.approve();self.move(200000,'bank-credit')
        finance.post(self.owner,self.cid,'tax_assess',self.evidence('assessment'),amount_kobo=10000,attested=True,reason='Independent tax assessment')
        self.move(-10000,'tax-bank','tax_pay');self.move(-20000,'cost-bank','direct_cost')
        s=finance.summary(self.cid);self.assertEqual((s['tax_paid'],s['direct_cost'],s['deferred']),(10000,20000,200000))
    def test_checkout_isolation_and_exact_net_bank(self):
        self.approve()
        with patch('accounts.campaign_checkout_r66.initialize',return_value='https://checkout.paystack.com/synthetic') as initialize:
            with self.assertRaises(PermissionError):checkout.start(self.other,self.cid,'https://example.test/commercial/')
            url=checkout.start(self.business,self.cid,'https://example.test/commercial/')
            self.assertEqual(checkout.start(self.business,self.cid,'https://example.test/commercial/'),url);self.assertEqual(initialize.call_count,1)
        i=checkout.intent(self.cid)
        with patch('accounts.campaign_checkout_r66.verify',return_value={'reference':i.payload['reference'],'status':'success','domain':'live','amount':200000,'currency':'NGN','fees':2000,'id':42,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):
            checkout.confirm(self.business,self.cid)
        self.assertEqual(finance.summary(self.cid)['collected'],0)
        with self.assertRaises(ValueError):self.move(200000,'wrong-bank','provider_receive')
        self.move(198000,'net-bank','provider_receive')
        self.assertEqual(finance.summary(self.cid)['collected'],200000)
        self.assertEqual(finance.summary(self.cid)['provider_fees'],2000)

    def test_r103_direct_residual_recognition(self):
        from cwic.models import BankMovement055m
        from .listing_service_r163 import publish_listing
        from .listing_rules_r163 import aware
        self.approve();self.move(200000,'r103-credit')
        c=svc.latest('campaign',self.cid)
        # Deliver only a genuinely published (synthetic) listing. The inherited
        # fixture used to forge closed state and omitted required publication.
        svc.set_category(self.owner,'event',0,True)
        with patch('django.utils.timezone.now',return_value=aware(c.payload['starts_at'])):
            published=publish_listing(self.owner,self.cid,c.pk,'Independent fixture publication')
        finish=aware(published.payload['ends_at'])+timedelta(seconds=1)
        with patch('django.utils.timezone.now',return_value=finish):
            svc.review_campaign(self.owner,self.cid,published.pk,'close',reason='Reviewed completed listing')
            self.move(-50000,'r103-unearned','refund','fee')
            before=BankMovement055m.objects.count()
            proof=self.evidence('r103-delivery')
            result=finance.post(self.owner,self.cid,'recognize',proof,attested=True,reason='Reviewed delivered remainder')
            self.assertEqual(result.payload['amount_kobo'],150000)
            self.assertEqual(finance.post(self.owner,self.cid,'recognize',proof,attested=True,reason='Reviewed delivered remainder').pk,result.pk)
            self.assertEqual(BankMovement055m.objects.count(),before)
            self.move(-10000,'r103-earned','refund','fee')
            s=finance.summary(self.cid)
            self.assertEqual((s['deferred'],s['net_revenue'],s['earned_refund']),(0,140000,10000))
