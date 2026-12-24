"""Native synthetic Django acceptance. No live provider or bank operations."""
from datetime import timedelta
import hashlib
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.utils import timezone
from cwic.models import FinanceAttachment, BankStatementLine, BankMovement055m, JournalLine
from .models import StudentUser, CommerceReceiptM01, GooglePurchaseM01, GoogleOrderM01, CampusBusinessSettings
from .google_itemised_settlement_r46 import allocate, history
from .google_tax_evidence_r45 import record_tax_evidence
from .test_google_r46_itemised_rules import BASE, PART, FULL

@override_settings(DEBUG=False,CW_GOOGLE_SETTLEMENT_ENABLED=True,CW_M14_FINANCIAL_CORE_ENABLED=True,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True,CW_TRUST_ENABLED=False)
class ItemisedNativeR46(TestCase):
    def setUp(self):
        self.owner=StudentUser.objects.create_superuser('owner-r46@example.test','synthetic-secret!')
        self.user=StudentUser.objects.create_user('student-r46@example.test','synthetic-secret!',email_verified=True)
        self.at=timezone.now()-timedelta(minutes=5)
        self.receipt=CommerceReceiptM01.objects.create(provider='google',reference='test-r46',user=self.user,sandbox=False)
        self.purchase=GooglePurchaseM01.objects.create(receipt=self.receipt,ciphertext='fixture-not-a-real-token')
        data=b'synthetic itemised report, not real money';self.evidence=hashlib.sha256(data).hexdigest()
        FinanceAttachment.objects.create(sha256=self.evidence,content=data,content_type='text/plain',size=len(data),uploaded_by=self.owner)
    def order(self,s):
        order=GoogleOrderM01.objects.create(purchase=self.purchase,order_id='GPA.1234-5678-9123-45678',amount_kobo=s['gross_kobo'],tax_kobo=s['tax_kobo'],refund_kobo=s['refund_kobo'],developer_net_kobo=s['net_kobo'],state='REFUNDED' if s==FULL else 'PARTIALLY_REFUNDED' if s==PART else 'PROCESSED',service_start=self.at-timedelta(days=30),service_end=self.at-timedelta(days=1),event_at=self.at-timedelta(minutes=1),reconciled_at=timezone.now())
        self.tax(order,s);return order
    def tax(self,order,s):
        record_tax_evidence(order,{'customer_total_kobo':s['gross_kobo'],'customer_tax_kobo':s['tax_kobo'],'customer_refund_kobo':s['refund_kobo'],'customer_refund_tax_kobo':s['refund_tax_kobo'],'developer_net_kobo':s['net_kobo']})
    def statement(self,ref,amount,at):
        return BankStatementLine.objects.create(fingerprint=hashlib.sha256(ref.encode()).hexdigest(),bank_reference=ref,signed_kobo=amount,occurred_at=at,imported_by=self.owner)
    def test_zero_initial_refund_and_replay(self):
        o=self.order(FULL);items=[{'order':o.pk,'snapshot':FULL}]
        ev=allocate(self.owner,'zero-r46',self.at,None,self.evidence,items)
        self.assertEqual(allocate(self.owner,'zero-r46',self.at,None,self.evidence,items).pk,ev.pk)
        self.assertEqual(history(o)[0],FULL);self.assertFalse(BankMovement055m.objects.exists())
        self.assertFalse(JournalLine.objects.filter(account='bank').exists())
        with self.assertRaises(ValueError):allocate(self.owner,'other-zero-r46',self.at,None,self.evidence,items)
    def test_signed_refund_and_tamper_detection(self):
        o=self.order(BASE);line=self.statement('credit-r46',55000,self.at)
        allocate(self.owner,'credit-r46',self.at,line.pk,self.evidence,[{'order':o.pk,'snapshot':BASE}])
        o.refund_kobo=35000;o.developer_net_kobo=27500;o.state='PARTIALLY_REFUNDED';o.event_at=self.at+timedelta(minutes=1);o.save()
        self.tax(o,PART);at=self.at+timedelta(minutes=2);debit=self.statement('debit-r46',-27500,at)
        allocate(self.owner,'debit-r46',at,debit.pk,self.evidence,[{'order':o.pk,'snapshot':PART}])
        self.assertEqual(history(o)[0],PART);self.assertEqual(BankMovement055m.objects.count(),2)
        JournalLine.objects.filter(account='bank',entry_id=BankMovement055m.objects.get(statement=debit).journal_id).update(credit_kobo=1)
        with self.assertRaises(ValueError):history(o)

    def test_r47_itemised_reward_snapshot_and_refund_revalidation(self):
        from .google_itemised_rewards_r47 import capture_one,verify
        from .models import SettledPaymentEvidenceM13
        o=self.order(BASE);line=self.statement('r47-reward',55000,self.at)
        allocate(self.owner,'r47-reward',self.at,line.pk,self.evidence,[{'order':o.pk,'snapshot':BASE}])
        self.assertEqual(capture_one(o.pk),1);self.assertEqual(capture_one(o.pk),0)
        row=SettledPaymentEvidenceM13.objects.get(provider='google',source_id=o.pk)
        self.assertEqual(verify(row).pk,o.pk)
        o.refund_kobo=35000;o.developer_net_kobo=27500;o.state='PARTIALLY_REFUNDED';o.event_at=self.at+timedelta(minutes=1);o.save();self.tax(o,PART)
        with self.assertRaises(ValueError):verify(row)
        at=self.at+timedelta(minutes=2);debit=self.statement('r47-reward-debit',-27500,at)
        allocate(self.owner,'r47-reward-debit',at,debit.pk,self.evidence,[{'order':o.pk,'snapshot':PART}])
        self.assertEqual(verify(row).refund_kobo,35000)

    def test_r47_stage_and_import_report_replay(self):
        from .google_earnings_stage_r47 import stage
        from .google_earnings_import_r47 import ingest
        from .test_google_r47_rules import report
        o=self.order(BASE);data=report([('Charge','700'),('Tax','-50'),('Google fee','-100')],Description=o.order_id)
        staged=stage(self.owner,data);self.assertEqual(stage(self.owner,data).pk,staged.pk)
        line=self.statement('r47-csv',55000,self.at)
        ev=ingest(self.owner,'r47-csv',self.at,line.pk,staged.payload['evidence'])
        self.assertEqual(ingest(self.owner,'r47-csv',self.at,line.pk,staged.payload['evidence']).pk,ev.pk)
        self.assertEqual(history(o)[0],BASE)

    def test_r47_unknown_report_does_not_bind_student_or_cash(self):
        from .google_earnings_stage_r47 import stage
        from .test_google_r47_rules import report,OID
        from .models import CommerceRecoveryCaseM01
        row=stage(self.owner,report([('Charge','700'),('Google fee','-100')]))
        self.assertEqual(row.payload['unknown'],[OID]);self.assertFalse(row.payload['money_moved'])
        self.assertTrue(CommerceRecoveryCaseM01.objects.filter(provider='google',reference=OID,kind='historical_order_inventory').exists())
        self.assertFalse(GoogleOrderM01.objects.exists());self.assertFalse(BankMovement055m.objects.exists())

@override_settings(DEBUG=False,CW_OWNER_MFA_REQUIRED=True,CW_TRUST_REQUIRED=True,CWIC_CANDIDATE_ENABLED=True,CW_STUDENT_CASH_REFERRALS='disabled',CW_M13_PERSONAL_POLICY_ENABLED=False,CW_TRUST_ENABLED=False)
class SharedPricingNativeR46(TestCase):
    def test_price_pending_and_joint_provider_confirmation(self):
        from .business_m09 import current
        from .google_shared_pricing_r46 import publish_price
        from .provider_prices_m10 import reconcile_manual_catalogues,checkout_allowed
        from .policy_runtime_m09 import sync_pending,verify_publication
        owner=StudentUser.objects.create_superuser('prices-r46@example.test','synthetic-secret!')
        CampusBusinessSettings.current();old,_=current();matches={'google':True,'paystack':False}
        def observe(name,config):
            return {'provider':name,'matches':matches[name],'monthly_kobo':80000 if matches[name] else 70000,'intro_kobo':30000,'snapshot_sha256':hashlib.sha256(name.encode()).hexdigest()}
        with patch('accounts.provider_prices_m10.configured_catalogues',return_value={'google','paystack'}),patch('accounts.provider_prices_m10._read_catalogue',side_effect=observe):
            row=publish_price(owner,old.pk if old else 0,'300','800','yes','Synthetic price review')
            self.assertFalse(CampusBusinessSettings.current().monthly_sales_enabled)
            self.assertFalse(verify_publication(row,allow_pending_price=True)['verified'])
            with self.assertRaises(ValueError):verify_publication(row)
            self.assertFalse(checkout_allowed('google'))
            reconcile_manual_catalogues();self.assertFalse(checkout_allowed('google'))
            matches['paystack']=True;reconcile_manual_catalogues();sync_pending(now=timezone.now())
            self.assertTrue(verify_publication(row)['verified']);self.assertTrue(checkout_allowed('google',80000))
            self.assertEqual(CampusBusinessSettings.current().monthly_price_ngn,800)
