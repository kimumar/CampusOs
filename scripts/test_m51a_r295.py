import unittest
from datetime import datetime, timedelta, timezone
from accounts.opay_reversal_rules_m51a import reviewed_sponsor_reversal, reviewed_reversal

class SponsorReversalRules(unittest.TestCase):
    def setUp(self):
        self.b={'provider':'opay','environment':'live','agreement':1,'invoice':2,'sponsor':3,'account':'sponsor-3','operator':'4','reference':'opay_'+'1'*32,'merchant':'a'*64,'amount_kobo':75000,'method':'transfer'}
        self.success={**self.b,'order':'1234567','status':'SUCCESS','voided':False}
        now=datetime(2026,12,14,tzinfo=timezone.utc)
        self.kw=dict(order='1234567',case_id='CASE-1',kind='refund',allocation='unused',amount=50000,occurred_at=now,funded_at=now-timedelta(days=1),bank_at=now+timedelta(hours=1),bank_amount=-50000,report_digest='b'*64,bank_digest='c'*64,credit_digests=('d'*64,'e'*64,'f'*64))
    def review(self,**kw):return reviewed_sponsor_reversal(self.b,self.success,**{**self.kw,**kw})
    def test_unused(self):
        p=self.review();self.assertEqual((p['agreement'],p['allocation'],p['amount_kobo']),(1,'unused',50000))
    def test_consumed(self):self.assertEqual(self.review(allocation='consumed')['allocation'],'consumed')
    def test_shared_case_identity(self):
        p=self.review();q=reviewed_reversal({**self.b,'payment':99},{**self.success,'payment':99},order='1234567',case_id='CASE-1',kind='refund',amount=50000,occurred_at=self.kw['occurred_at'],verified_at=self.kw['funded_at'],report_digest='b'*64,clearing_digest='c'*64);self.assertEqual(p['review_key'],q['reference'])
    def test_wrong_debit(self):
        for n in (50000,-49999,-50001,True):
            with self.subTest(n=n),self.assertRaises(ValueError):self.review(bank_amount=n)
    def test_credit_reuse(self):
        for d in self.kw['credit_digests']:
            with self.subTest(d=d),self.assertRaises(ValueError):self.review(report_digest=d)
            with self.subTest(d=d),self.assertRaises(ValueError):self.review(bank_digest=d)
    def test_wrong_allocation(self):
        with self.assertRaises(ValueError):self.review(allocation='unknown')
    def test_bad_chronology(self):
        with self.assertRaises(ValueError):self.review(bank_at=self.kw['funded_at'])
        with self.assertRaises(ValueError):self.review(funded_at=self.kw['bank_at'])
    def test_bad_case_or_amount(self):
        for kw in ({'case_id':''},{'kind':'pending'},{'amount':75001,'bank_amount':-75001},{'amount':True,'bank_amount':-1}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.review(**kw)
    def test_success_mismatch(self):
        self.success['voided']=True
        with self.assertRaises(ValueError):self.review()
    def test_foreign_sponsor(self):
        self.b['account']='sponsor-99';self.success['account']='sponsor-99'
        with self.assertRaises(ValueError):self.review()

class RedactedReviewQueue(unittest.TestCase):
    def test_only_amounts(self):
        from accounts.opay_bank_rules_m51a import redacted_credit_summary
        p={'gross_kobo':75000,'fee_kobo':1000,'net_kobo':74000,'secret':'hidden','account':'private'}
        self.assertEqual(redacted_credit_summary(p),{'gross_kobo':75000,'fee_kobo':1000,'net_kobo':74000})
    def test_wrong_arithmetic_or_type(self):
        from accounts.opay_bank_rules_m51a import redacted_credit_summary
        for p in ({},{'gross_kobo':100,'fee_kobo':0,'net_kobo':1},{'gross_kobo':True,'fee_kobo':0,'net_kobo':1}):self.assertIsNone(redacted_credit_summary(p))
