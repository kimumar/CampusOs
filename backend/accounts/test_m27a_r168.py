"""Django acceptance methods for the R168 checkpoint. Execute with the real project runtime."""
import hashlib
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from django.contrib.auth import get_user_model
from cwic.models import University, FinanceAttachment, DomainEvent, JournalEntry
from cwic.finance055k import review_nonbank_adjustment,record_adjustment
from .university_ad_pricing_m27a import quote_for_submission,validate_invoice,require_sellable

class M27ADatabaseTests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.owner=U.objects.create_superuser(email='m27a-owner@example.test',password='synthetic')
        self.other=U.objects.create_user(email='m27a-student@example.test',password='synthetic',email_verified=True)
        self.now=timezone.now()-timedelta(minutes=5)
        raw=b'%PDF-synthetic-owner-reviewed-adjustment';self.digest=hashlib.sha256(raw).hexdigest()
        FinanceAttachment.objects.create(sha256=self.digest,content=raw,content_type='application/pdf',size=len(raw),uploaded_by=self.owner)
        self.a=University.objects.create(code='m27a-a',name='Synthetic A')
        self.b=University.objects.create(code='m27a-b',name='Synthetic B')
    def args(self):
        return dict(actor=self.owner,reference='r168-test-adjustment',reason='Reviewed expense classification',evidence=self.digest,occurred_at=self.now,debit='office_expense',credit='other_expense',signed_kobo=0,attested=True)
    def test_real_registry_query_and_duplicate_price(self):
        q=quote_for_submission([self.b.pk,self.a.pk,self.b.pk]);self.assertEqual(q['amount_kobo'],900000)
        with self.assertRaises(ValueError):quote_for_submission([self.a.pk,2**62])
        d={'terms':{'kind':'event','amount_kobo':q['amount_kobo'],'days':5},'university':q['university_ids'][0],'university_ids':q['university_ids'],'university_ad_quote':q}
        self.assertEqual(validate_invoice(d,{'total_kobo':900000,'university_ad_quote':q}),q)
        # R169 canonical preference migration permits reviewed quotes for existing records.
        require_sellable(d)
    def test_zero_adjustment_replay_never_creates_journal(self):
        args=self.args();r=review_nonbank_adjustment(**args)
        self.assertEqual(review_nonbank_adjustment(**args).pk,r.pk)
        self.assertFalse(JournalEntry.objects.filter(reference='adjustment:'+args['reference']).exists())
        self.assertEqual(DomainEvent.objects.filter(kind='finance.nonbank_adjustment_m27a').count(),1)
        with self.assertRaises(ValueError):review_nonbank_adjustment(**(args|{'signed_kobo':100}))
        legacy={k:v for k,v in args.items() if k not in ('signed_kobo','attested')}
        with self.assertRaises(ValueError):record_adjustment(**legacy,amount=100)
    def test_signed_adjustment_reversal_direction_and_replay(self):
        args=self.args()|{'signed_kobo':-12000};r=review_nonbank_adjustment(**args)
        self.assertEqual(review_nonbank_adjustment(**args).pk,r.pk)
        j=JournalEntry.objects.get(reference='adjustment:'+args['reference'])
        self.assertEqual(set(j.lines.values_list('account','debit_kobo','credit_kobo')),{('other_expense',12000,0),('office_expense',0,12000)})
        with self.assertRaises(ValueError):review_nonbank_adjustment(**(args|{'signed_kobo':-1}))
    def test_unauthorized_or_bank_adjustment_rejected(self):
        with self.assertRaises(PermissionError):review_nonbank_adjustment(**(self.args()|{'actor':self.other}))
        with self.assertRaises(ValueError):review_nonbank_adjustment(**(self.args()|{'debit':'bank','signed_kobo':100}))
        with self.assertRaises(ValueError):review_nonbank_adjustment(**(self.args()|{'attested':False}))
