"""Disposable direct OPay partial/grouped posting via the existing bank writer."""
from unittest.mock import patch
from django.utils import timezone
from cwic.models import BankMovement055m,DomainEvent,JournalEntry
from cwic.services import record_event
from .test_group_c_r65_native import DirectCampaignNative
from . import campaign_checkout_r66 as checkout,campaigns_r64 as campaigns,campaign_finance_r65 as finance
from . import opay_live_m51a as live,opay_grouped_r350 as grouped,campaign_settlement_r67 as shared
from .opay_contract_m51a import Quote
from .opay_checkout_rules_m51a import live_commercial_binding
from .models import CommerceReceiptM01

class OPayGroupedDirect(DirectCampaignNative):
    def bind(self,cid,invoice,c,tag,order):
        campaigns.review_campaign(self.owner,cid,c.pk,'approve',reason='Synthetic reviewed contract',contract_digest=invoice.payload['evidence'])
        q=Quote('opay_'+tag*32,200000,str(self.business.pk),'transfer')
        b=live_commercial_binding(campaign=cid,invoice=invoice.pk,route='direct',account=str(self.business.pk),amount_kobo=200000,quote=q,merchant='12345')
        record_event(key='r66-campaign-checkout:'+cid,kind=checkout.INTENT,payload=b)
        live._claim(q,b,order)
        record_event(key='opay-live-commercial-success:'+q.reference,kind=live.SUCCESS,payload={**b,'order':order,'status':'SUCCESS','voided':False})
        CommerceReceiptM01.objects.create(user=self.business,provider='opay',sandbox=False,reference=q.reference,amount_kobo=200000,state='verified')
        return {'campaign':cid,'order':order,'paid_at':timezone.now().isoformat(),'gross_total':200000,'fee_total':2000,'gross':80000,'fee':800}
    def submit_group(self,items,tag):
        line,d=self.bank(sum(x['gross']-x['fee'] for x in items),tag)
        report={'digest':self.evidence(tag+'-provider'),'items':items}
        raw='\n'.join(f"{x['campaign']},{x['gross']}" for x in items)
        return line,d,report,raw
    def write(self,case):
        line,d,report,raw=case
        return shared.settle(self.owner,line,d,raw,True,opay_report=report)
    def test_partial_groups_reconcile_and_replay(self):
        a=self.bind(self.cid,self.invoice,self.c,'a','1234')
        # One partial, followed by its final positive tranche.
        first=self.submit_group([a],'synthetic-partial')
        second=self.submit_group([{**a,'gross':120000,'fee':1200}],'synthetic-rest')
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_grouped_rules_r350.GROUPED_SETTLEMENT_CONTRACT_ACCEPTED',True):
            one=self.write(first);self.assertEqual(one.pk,self.write(first).pk)
            two=self.write(second);self.assertEqual(two.pk,self.write(second).pk)
            self.assertEqual(BankMovement055m.objects.filter(kind='campaign_batch_r67').count(),2)
            self.assertEqual(shared.validate_batch(one).statement_id,first[0])
            self.assertEqual(shared.validate_batch(two).statement_id,second[0])
            self.assertEqual(finance.summary(self.cid)['collected'],200000)
            self.assertEqual(finance.summary(self.cid)['provider_fees'],2000)
            self.assertTrue(checkout.provider_hold(self.cid))
            self.assertEqual(DomainEvent.objects.filter(kind=grouped.RECEIPT).count(),1)
    def test_gate_and_fee_mismatch_rollback(self):
        a=self.bind(self.cid,self.invoice,self.c,'a','1234')
        case=self.submit_group([{**a,'fee':799}],'synthetic-wrong-fee')
        before=JournalEntry.objects.count()
        with self.assertRaises(ValueError):self.write(case)
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_grouped_rules_r350.GROUPED_SETTLEMENT_CONTRACT_ACCEPTED',True):
            with self.assertRaises(ValueError):self.write(case)
        self.assertEqual(JournalEntry.objects.count(),before)
        self.assertFalse(DomainEvent.objects.filter(kind=grouped.RECEIPT).exists())

    def test_grouped_direct_refund_exact_already_collected(self):
        from .opay_commercial_reversal_m51a import post
        a=self.bind(self.cid,self.invoice,self.c,'a','1234')
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_grouped_rules_r350.GROUPED_SETTLEMENT_CONTRACT_ACCEPTED',True):
            self.write(self.submit_group([a],'r351-credit'))
            c=campaigns.latest('campaign',self.cid)
            # Use exact existing rejection workflow only after reviewed funding.
            c=campaigns.review_campaign(self.owner,self.cid,c.pk,'close',reason='Reviewed closure')
            report=self.evidence('r351-failed-provider-case')
            at=timezone.now();line,digest=self.bank(-80000,'r351-refund')
            with patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
                row=post(self.owner,self.cid,c.pk,line,'r351-final','refund',80000,at,report,digest,True,'Reviewed independent final case',80000)
                self.assertEqual(row.pk,post(self.owner,self.cid,c.pk,line,'r351-final','refund',80000,at,report,digest,True,'Reviewed independent final case',80000).pk)
        self.assertEqual(finance.summary(self.cid)['fee_refund'],80000)
