import unittest
from datetime import datetime,timedelta,timezone
from .promotion_rules_m15 import charged_refund_credit,reservation_matches
from .paid_conversion_rules_r19 import first_retained_period
from cwic.legal_digest_r19 import document_digest

class R19Rules(unittest.TestCase):
    def test_promotion_full_cash_refund(self):
        self.assertEqual(charged_refund_credit(100000,30000,70000,35000,0),(15000,15000))
        self.assertEqual(charged_refund_credit(100000,30000,70000,70000,15000),(15000,30000))
        self.assertEqual(charged_refund_credit(100000,30000,70000,70000,30000),(0,30000))
    def test_promotion_invalid_evidence(self):
        for args in [(100,30,70,71,0),(100,30,70,0,1),(100,30,71,1,0),(100,30,70,True,0)]:
            with self.assertRaises(ValueError):charged_refund_credit(*args)
    def test_reservation_exact_terms(self):
        quote={'campaign_id':1,'code':'TEST','base_amount_kobo':100000,'discount_kobo':30000,'charged_amount_kobo':70000,'provider':'paystack_web','policy_id':2}
        kw=dict(campaign_id=1,code='TEST',base=100000,discount=30000,charged=70000,policy_id=2)
        self.assertTrue(reservation_matches(quote,**kw));self.assertFalse(reservation_matches({**quote,'charged_amount_kobo':69999},**kw))
    def test_legal_content_digest(self):
        a=document_digest('terms',1,'Terms','Body')
        self.assertEqual(len(a),64);self.assertNotEqual(a,document_digest('terms',2,'Terms','Body'));self.assertNotEqual(a,document_digest('terms',1,'Terms','Changed'))
    def test_first_retained_conversion(self):
        t=datetime(2026,1,1,tzinfo=timezone.utc);d=timedelta(days=30)
        rows=[dict(provider='paystack',source_id=i+1,service_start=t+i*d,service_end=t+(i+1)*d,bank_at=t+i*d,gross_kobo=30000,net_kobo=29000) for i in range(2)]
        refunded={('paystack',1):30000,('paystack',2):0}
        self.assertEqual(first_retained_period(rows,refunded,t,t+d,t+2*d)['source_id'],2)
        self.assertIsNone(first_retained_period(rows,refunded,t+d+timedelta(seconds=1),t+d,t+2*d))
        self.assertIsNone(first_retained_period(rows,{('paystack',1):0,('paystack',2):0},t,t+d,t+2*d))
        with self.assertRaises(ValueError):first_retained_period(rows,{('paystack',1):0},t,t,t+2*d)
