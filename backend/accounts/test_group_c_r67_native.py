"""Disposable ORM integration fixtures, no live provider call."""
from unittest.mock import patch
from django.utils import timezone
from cwic.models import JournalLine
from .test_group_c_r66_native import GroupC66Direct
from . import campaign_checkout_r66 as checkout,campaign_finance_r65 as finance,campaign_settlement_r67 as settlement

class GroupC67Native(GroupC66Direct):
    def test_partial_bank_allocation_and_replay(self):
        self.approve()
        with patch('accounts.campaign_checkout_r66.initialize',return_value='https://checkout.paystack.com/synthetic'):
            checkout.start(self.business,self.cid,'https://example.test/commercial/')
        i=checkout.intent(self.cid)
        with patch('accounts.campaign_checkout_r66.verify',return_value={'reference':i.payload['reference'],'status':'success','domain':'live','amount':200000,'currency':'NGN','fees':2000,'id':43,'customer':{'email':self.business.email},'paid_at':timezone.now().isoformat()}):
            checkout.confirm(self.business,self.cid)
        l,d=self.bank(79200,'batch-one');raw=f'{self.cid},80000'
        b=settlement.settle(self.owner,l,d,raw,True)
        self.assertEqual(settlement.settle(self.owner,l,d,raw,True).pk,b.pk)
        self.assertEqual(finance.summary(self.cid)['collected'],80000)
        l2,d2=self.bank(118800,'batch-two');settlement.settle(self.owner,l2,d2,f'{self.cid},120000',True)
        s=finance.summary(self.cid);self.assertEqual((s['collected'],s['provider_fees']),(200000,2000))
        with self.assertRaises(ValueError):settlement.settle(self.owner,l2,d2,f'{self.cid},50000',True)
        JournalLine.objects.filter(entry__reference=b.key,account='bank').update(debit_kobo=79199)
        with self.assertRaises(ValueError):finance.summary(self.cid)
