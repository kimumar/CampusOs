"""Synthetic reviewed M15 OPay standalone debit; no provider calls."""
from unittest.mock import patch
from django.utils import timezone
from cwic.models import DomainEvent, BankMovement055m
from cwic.services import record_event
from .test_group_c_r68_native import GroupC68Native
from .models import CommerceReceiptM01
from .opay_contract_m51a import Quote
from .opay_checkout_rules_m51a import live_commercial_binding
from . import (campaigns_r64 as campaigns, campaign_checkout_r66 as checkout,
               opay_live_m51a as live, opay_bank_m51a as bank,
               opay_commercial_reversal_m51a as reversal, commercial_advance_r66 as advance)

class OPayM15Reversal(GroupC68Native):
    def prepare_opay(self):
        a,c,cid=self.m15()
        q=Quote('opay_'+'b'*32,100000,str(self.business.pk),'transfer')
        b=live_commercial_binding(campaign=cid,invoice=a.pk,route='m15',account=str(self.business.pk),amount_kobo=100000,quote=q,merchant='12345')
        record_event(key='r66-campaign-checkout:'+cid,kind=checkout.INTENT,payload=b)
        live._claim(q,b,'1234567')
        record_event(key='opay-live-commercial-success:'+q.reference,kind=live.SUCCESS,payload={**b,'order':'1234567','status':'SUCCESS','voided':False})
        CommerceReceiptM01.objects.create(user=self.business,provider='opay',sandbox=False,reference=q.reference,amount_kobo=100000,state='verified')
        paid=timezone.now();line,d=self.bank(99000,'m15-opay-credit')
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            e=bank.fund(self.owner,cid,c.pk,line,self.evidence('m15-provider-credit'),d,'1234567',100000,1000,99000,paid,True)
        c=campaigns.latest('campaign',cid)
        c=campaigns.review_campaign(self.owner,cid,c.pk,'close',reason='Synthetic cancellation')
        at=timezone.now();debit,proof=self.bank(-10000,'m15-final-debit')
        args=(self.owner,cid,c.pk,debit,'m15-case','refund',10000,at,self.evidence('m15-final-case'),proof,True,'Reviewed final case',10000)
        return a,e,args
    def test_m15_generic_return_rejected(self):
        a,e,args=self.prepare_opay()
        with self.assertRaises(ValueError):advance.return_advance(self.owner,e.pk,args[3],args[9],True)
        self.assertFalse(BankMovement055m.objects.filter(statement_id=args[3]).exists())
    def test_m15_reviewed_return_replay(self):
        a,e,args=self.prepare_opay()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
            x=reversal.post(*args);y=reversal.post(*args)
        self.assertEqual(x.pk,y.pk)
        self.assertEqual(advance.state(a)['returned'],10000)
        self.assertEqual(BankMovement055m.objects.filter(statement_id=args[3]).count(),1)
        self.assertTrue(checkout.provider_hold(args[1]))
    def test_m15_final_case_disabled(self):
        a,e,args=self.prepare_opay()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):
            with self.assertRaises(ValueError):reversal.post(*args)
        self.assertFalse(DomainEvent.objects.filter(kind=reversal.KIND).exists())
    def test_m15_writer_failure_rolls_back(self):
        a,e,args=self.prepare_opay()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True),patch('accounts.commercial_reversal_r68.return_advance',side_effect=ValueError('synthetic writer failure')):
            with self.assertRaises(ValueError):reversal.post(*args)
        self.assertFalse(DomainEvent.objects.filter(kind=reversal.KIND).exists())
        self.assertFalse(BankMovement055m.objects.filter(statement_id=args[3]).exists())

    def test_grouped_m15_case_two_original_tranches(self):
        from .campaign_settlement_r67 import settle
        a,c,cid=self.m15()
        q=Quote('opay_'+'b'*32,100000,str(self.business.pk),'transfer')
        b=live_commercial_binding(campaign=cid,invoice=a.pk,route='m15',account=str(self.business.pk),amount_kobo=100000,quote=q,merchant='12345')
        record_event(key='r66-campaign-checkout:'+cid,kind=checkout.INTENT,payload=b)
        live._claim(q,b,'1234567')
        record_event(key='opay-live-commercial-success:'+q.reference,kind=live.SUCCESS,payload={**b,'order':'1234567','status':'SUCCESS','voided':False})
        CommerceReceiptM01.objects.create(user=self.business,provider='opay',sandbox=False,reference=q.reference,amount_kobo=100000,state='verified')
        paid=timezone.now().isoformat()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_grouped_rules_r350.GROUPED_SETTLEMENT_CONTRACT_ACCEPTED',True):
            for amount,fee,tag in ((40000,400,'first'),(60000,600,'second')):
                line,d=self.bank(amount-fee,'r351-'+tag)
                report={'digest':self.evidence('r351-report-'+tag),'items':[{'campaign':cid,'order':'1234567','gross_total':100000,'fee_total':1000,'gross':amount,'fee':fee,'paid_at':paid}]}
                settle(self.owner,line,d,f'{cid},{amount}',True,opay_report=report)
            advances=list(advance.advance_rows(a))
            c=campaigns.latest('campaign',cid)
            c=campaigns.review_campaign(self.owner,cid,c.pk,'close',reason='Synthetic cancellation')
            at=timezone.now();line,d=self.bank(-10000,'r351-case-debit')
            args=(self.owner,cid,c.pk,line,'r351-m15-case','refund',10000,at,self.evidence('r351-final-case'),d,True,'Reviewed independent final',10000)
            raw=f'{advances[0].pk},4000\n{advances[1].pk},6000'
            with patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
                result=reversal.post(*args,allocations=raw)
                self.assertEqual(result.pk,reversal.post(*args,allocations=raw).pk)
            self.assertEqual(advance.state(a)['returned'],10000)
            self.assertEqual(BankMovement055m.objects.filter(statement_id=line).count(),1)
        self.assertEqual(advance.state(a)['returned'],10000)
