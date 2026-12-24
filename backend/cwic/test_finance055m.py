from datetime import timedelta
from django.test import TestCase,override_settings
from django.utils import timezone
from django.contrib.auth import get_user_model
from .models import FinanceAttachment,BankStatementLine,JournalLine,FinanceClose
from .accounting055m import record_bank_movement,approve_balance,assess_tax
from .finance054 import close_period
import hashlib

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=True,CW_OWNER_MFA_REQUIRED=False)
class Accounting055mTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_superuser(email='accounting055m@example.test',password='synthetic')
        self.start=timezone.now()-timedelta(days=2);self.end=timezone.now()-timedelta(days=1)
        raw=b'%PDF-synthetic-accounting';self.digest=hashlib.sha256(raw).hexdigest()
        FinanceAttachment.objects.create(sha256=self.digest,content=raw,content_type='application/pdf',size=len(raw),uploaded_by=self.owner)
    def line(self,ref,amount,date):
        return BankStatementLine.objects.create(fingerprint=hashlib.sha256(ref.encode()).hexdigest(),bank_reference=ref,signed_kobo=amount,occurred_at=date,imported_by=self.owner)
    def move(self,line,kind):
        return record_bank_movement(actor=self.owner,statement_id=line.pk,kind=kind,evidence=self.digest)
    def test_proof_and_period_close(self):
        capital=self.line('capital',10000,self.start+timedelta(hours=1));self.move(capital,'capital_contribution')
        eq=self.line('equipment',-2000,self.start+timedelta(hours=2));self.move(eq,'equipment_purchase')
        with self.assertRaises(ValueError):close_period(self.owner,self.end,self.digest)
        with self.assertRaises(ValueError):approve_balance(actor=self.owner,start=self.start,end=self.end,opening=0,closing=9000,evidence=self.digest)
        approve_balance(actor=self.owner,start=self.start,end=self.end,opening=0,closing=8000,evidence=self.digest)
        close_period(self.owner,self.end,self.digest);self.assertEqual(FinanceClose.objects.get(pk=1).closed_before,self.end)
    def test_tax_cannot_pay_more_than_assessed(self):
        assess_tax(actor=self.owner,reference='tax001',amount=1000,date=self.start,evidence=self.digest,reason='Reviewed synthetic assessment')
        line=self.line('tax-over',-1001,self.start+timedelta(hours=1))
        with self.assertRaises(ValueError):self.move(line,'tax_payment')
        line2=self.line('tax-exact',-1000,self.start+timedelta(hours=2));self.move(line2,'tax_payment')
        self.assertEqual(JournalLine.objects.filter(account='tax_payable',credit_kobo=1000).count(),1)
    def test_movement_idempotence(self):
        a=self.line('capital',500,self.start);self.assertEqual(self.move(a,'capital_contribution').pk,self.move(a,'capital_contribution').pk)
        with self.assertRaises(ValueError):self.move(a,'equipment_purchase')

    def test_finance_console_denies_revoked_owner_before_queue_write(self):
        from django.test import RequestFactory
        from .owner_finance053 import finance_console
        from unittest.mock import patch
        request=RequestFactory().post('/owner/finance/',{'action':'provider_case_refresh','case_id':'1'},secure=True)
        request.user=self.owner
        get_user_model().objects.filter(pk=self.owner.pk).update(is_superuser=False)
        # CSRF remains independently enforced; isolate the transaction guard here.
        request._dont_enforce_csrf_checks=True
        with patch('cwic.models.ProviderCase055l.objects.filter') as cases:
            response=finance_console(request)
        self.assertEqual(response.status_code,403);cases.assert_not_called()
