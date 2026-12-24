"""Disposable direct-invoice finance integration; synthetic evidence only."""
from unittest.mock import patch
from django.utils import timezone
from cwic.models import DomainEvent, BankMovement055m, JournalEntry
from cwic.services import record_event
from .test_group_c_r65_native import DirectCampaignNative
from . import campaign_checkout_r66 as checkout, campaigns_r64 as campaigns, campaign_finance_r65 as finance
from . import opay_live_m51a as live, opay_bank_m51a as bank
from .models import CommerceReceiptM01
from .opay_contract_m51a import Quote
from .opay_checkout_rules_m51a import live_commercial_binding

class OPayBankDirect(DirectCampaignNative):
    def prepare(self):
        c=campaigns.review_campaign(self.owner,self.cid,self.c.pk,'approve',reason='Synthetic reviewed contract',contract_digest=self.digest)
        q=Quote('opay_'+'a'*32,200000,str(self.business.pk),'transfer')
        b=live_commercial_binding(campaign=self.cid,invoice=self.invoice.pk,route='direct',account=str(self.business.pk),amount_kobo=200000,quote=q,merchant='12345')
        record_event(key='r66-campaign-checkout:'+self.cid,kind=checkout.INTENT,payload=b)
        live._claim(q,b,'1234567')
        record_event(key='opay-live-commercial-success:'+q.reference,kind=live.SUCCESS,payload={**b,'order':'1234567','status':'SUCCESS','voided':False})
        self.row=CommerceReceiptM01.objects.create(user=self.business,provider='opay',sandbox=False,reference=q.reference,amount_kobo=200000,state='verified')
        paid=timezone.now();line,d=self.bank(198000,'synthetic-bank')
        self.args=(self.owner,self.cid,c.pk,line,self.evidence('synthetic-provider-report'),d,'1234567',200000,2000,198000,paid,True)
    def test_single_credit_posts_once_and_holds_delivery(self):
        self.prepare()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            first=bank.fund(*self.args);second=bank.fund(*self.args)
        self.assertEqual(first.pk,second.pk)
        self.assertEqual(BankMovement055m.objects.filter(statement_id=self.args[3]).count(),1)
        summary=finance.summary(self.cid)
        self.assertEqual((summary['collected'],summary['provider_fees']),(200000,2000))
        self.assertTrue(checkout.provider_hold(self.cid))
    def test_writer_failure_rolls_back_review(self):
        self.prepare();before=JournalEntry.objects.count()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch.object(finance,'post',side_effect=ValueError('synthetic writer failure')):
            with self.assertRaises(ValueError):bank.fund(*self.args)
        self.assertFalse(DomainEvent.objects.filter(kind=bank.KIND).exists())
        self.assertEqual(JournalEntry.objects.count(),before)
    def test_adverse_receipt_cannot_fund(self):
        self.prepare();self.row.state='review';self.row.save(update_fields=['state'])
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            with self.assertRaises(ValueError):bank.fund(*self.args)
        self.assertFalse(DomainEvent.objects.filter(kind=bank.KIND).exists())
