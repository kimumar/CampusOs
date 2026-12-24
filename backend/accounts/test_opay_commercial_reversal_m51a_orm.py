"""Disposable synthetic direct commercial final case tests; no provider calls."""
from unittest.mock import patch
from django.utils import timezone
from cwic.models import DomainEvent, BankMovement055m
from .test_opay_bank_m51a_orm import OPayBankDirect
from . import opay_bank_m51a as bank, opay_commercial_reversal_m51a as reversal, campaign_finance_r65 as finance, campaigns_r64 as campaigns

class OPayCommercialReversal(OPayBankDirect):
    def reversal_args(self):
        self.prepare()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True):bank.fund(*self.args)
        c=campaigns.latest('campaign',self.cid)
        # Existing approved campaign must be closed before a reversal.
        c=campaigns.review_campaign(self.owner,self.cid,c.pk,'close',reason='Synthetic independently reviewed cancellation')
        at=timezone.now();line,digest=self.bank(-10000,'synthetic-final-debit')
        return (self.owner,self.cid,c.pk,line,'final-case-1','refund',10000,at,self.evidence('synthetic-final-case'),digest,True,'Independent final case',10000)
    def test_disabled_contract(self):
        with self.assertRaises(ValueError):reversal.post(None,'',0,0,'','refund',1,None,'','',True,'',1)
    def test_generic_refund_cannot_bypass(self):
        self.prepare();line,digest=self.bank(-10000,'synthetic-unbound-debit')
        with self.assertRaises(ValueError):finance.post(self.owner,self.cid,'refund',digest,statement_id=line,bucket='fee',attested=True,reason='Unbound reversal')
    def test_final_case_replays_once(self):
        args=self.reversal_args()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
            first=reversal.post(*args);second=reversal.post(*args)
        self.assertEqual(first.pk,second.pk);self.assertEqual(BankMovement055m.objects.filter(statement_id=args[3]).count(),1)
    def test_writer_failure_rolls_back_case(self):
        args=self.reversal_args()
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True),patch.object(finance,'post',side_effect=ValueError('synthetic writer failure')):
            with self.assertRaises(ValueError):reversal.post(*args)
        self.assertFalse(DomainEvent.objects.filter(kind=reversal.KIND).exists())
