"""Synthetic grouped funding uses the existing bank movement and journals."""
from unittest.mock import patch
from datetime import timedelta
from django.test import override_settings
from django.utils import timezone
from cwic.models import BankMovement055m,BankStatementLine,JournalEntry,JournalLine
from .test_opay_sponsor_m51a_orm import SponsorshipOPay
from . import opay_sponsor_m51a as sponsor, opay_live_m51a as live
from . import opay_grouped_sponsor_r351 as grouped,campaign_settlement_r67 as batch
from .models import CommerceReceiptM01
from .opay_contract_m51a import Quote
from cwic.services import record_event
from .sponsorship_m05 import create_agreement,revoke_agreement
from .invoices_m15_r12 import issue,projection


@override_settings(CW_M15_COMMERCIAL_POSTING_ENABLED=True,CW_M15_SPONSOR_INSTALLMENTS_ENABLED=True,
    CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True)
class GroupedSponsor(SponsorshipOPay):
    def bind(self,row,tag,order):
        q=Quote('opay_'+tag*32,75000,f'sponsor-{row.sponsor_id}','transfer')
        b=sponsor._binding(row,sponsor._invoice(row),q,live.merchant_digest('12345'),self.owner.pk)
        record_event(key=f'opay-sponsor-intent:{row.pk}',kind=sponsor.INTENT,payload=b)
        live._claim(q,b,order)
        record_event(key='opay-sponsor-success:'+q.reference,kind=live.SUCCESS,payload={**b,'order':order,'status':'SUCCESS','voided':False})
        CommerceReceiptM01.objects.create(user=self.owner,provider='opay',sandbox=False,reference=q.reference,amount_kobo=75000,state='verified')
        return {'agreement':row.pk,'order':order,'paid_at':timezone.now().isoformat(),
            'gross_total':75000,'fee_total':1000,'gross':30000,'fee':400}
    def submit(self,items,tag):
        bank=self.evidence((tag+'-bank').encode())
        line=BankStatementLine.objects.create(fingerprint=bank,bank_reference=tag,
            occurred_at=timezone.now(),signed_kobo=sum(x['gross']-x['fee'] for x in items),imported_by=self.owner)
        report={'digest':self.evidence((tag+'-report').encode()),'items':items}
        return line,bank,report
    def write(self,case):
        return batch.settle(self.owner,case[0].pk,case[1],'',True,opay_report=case[2])
    def test_grouped_two_sponsors_partial_replay_and_journal(self):
        b=create_agreement(self.owner,self.sponsor.pk,self.uni.pk,'r351-second',1,75000,self.evidence(b'second-contract'))
        invoice_b=issue(self.owner,b.pk,timezone.now()+timedelta(days=1))
        aitem=self.bind(self.a,'a','12345');bitem=self.bind(b,'b','12346')
        first=self.submit([aitem,bitem],'r351-first')
        second=self.submit([{**aitem,'gross':45000,'fee':600},{**bitem,'gross':45000,'fee':600}],'r351-final')
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_grouped_rules_r350.GROUPED_SETTLEMENT_CONTRACT_ACCEPTED',True):
            one=self.write(first);self.assertEqual(one.pk,self.write(first).pk)
            self.a.refresh_from_db();self.assertEqual(self.a.state,'draft')
            self.assertEqual(projection(self.invoice)['funded_kobo'],30000)
            two=self.write(second);self.assertEqual(two.pk,self.write(second).pk)
            self.a.refresh_from_db();b.refresh_from_db()
            self.assertEqual(self.a.movement_id,b.movement_id);self.assertTrue(self.a.grouped_funding and b.grouped_funding)
            self.assertEqual(self.a.state,'active');self.assertEqual(b.state,'active')
        self.assertEqual(BankMovement055m.objects.filter(kind='campaign_batch_r67').count(),2)
        self.assertEqual(projection(self.invoice)['funded_kobo'],75000)
        self.assertEqual(projection(invoice_b)['funded_kobo'],75000)
        e=grouped.events(self.a).last()
        JournalLine.objects.filter(entry_id=e.payload['journal'],account='processing_expense').update(debit_kobo=599)
        with self.assertRaises(ValueError):projection(self.invoice)
    def test_grouped_gate_wrong_fee_rollback(self):
        a=self.bind(self.a,'c','12347');case=self.submit([{**a,'fee':399}],'r351-wrong')
        before=JournalEntry.objects.count()
        with self.assertRaises(ValueError):self.write(case)
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_grouped_rules_r350.GROUPED_SETTLEMENT_CONTRACT_ACCEPTED',True):
            with self.assertRaises(ValueError):self.write(case)
        self.assertEqual(JournalEntry.objects.count(),before)
        self.assertFalse(grouped.events(self.a).exists())
    def test_revoked_partial_grouped_sponsor_unused_debit(self):
        from .opay_sponsor_reversal_m51a import post
        from .sponsor_invoice_r14 import returned
        item=self.bind(self.a,'d','12348')
        with patch('accounts.opay_contract_m51a.LIVE_CONTRACT_ACCEPTED',True),patch('accounts.opay_grouped_rules_r350.GROUPED_SETTLEMENT_CONTRACT_ACCEPTED',True):
            self.write(self.submit([item],'r351-before-refund'))
            revoke_agreement(self.owner,self.a.pk)
            report=self.evidence(b'r351-case-report');bank=self.evidence(b'r351-bank-debit')
            at=timezone.now();line=BankStatementLine.objects.create(fingerprint=bank,bank_reference='r351-return',occurred_at=timezone.now(),signed_kobo=-30000,imported_by=self.owner)
            with patch('accounts.opay_reversal_m51a.FINAL_REVERSAL_CONTRACT_ACCEPTED',True):
                post(self.owner,self.a.pk,line.pk,'r351-case','refund','unused',30000,at,report,bank,'Reviewed actual final refund',True)
            self.a.refresh_from_db();self.assertEqual(returned(self.a),30000)
        self.assertEqual(returned(self.a),30000)
