import unittest
from datetime import datetime, timedelta, timezone
from .google_itemised_rules_r46 import snapshot, transitions, order_lines, retained, bank_lines
from cwic.policy import balanced_posting

START=datetime(2026,11,1,tzinfo=timezone.utc)
END=START+timedelta(days=30)
HALF=START+timedelta(days=15)
BASE=dict(gross_kobo=70000,tax_kobo=5000,fee_kobo=10000,refund_kobo=0,refund_tax_kobo=0,fee_credit_kobo=0,net_kobo=55000)
PART=dict(BASE,refund_kobo=35000,refund_tax_kobo=2500,fee_credit_kobo=5000,net_kobo=27500)
FULL=dict(BASE,refund_kobo=70000,refund_tax_kobo=5000,fee_credit_kobo=10000,net_kobo=0)

def bal(lines,account):return sum(d-c for a,d,c in lines if a==account)

class ItemisedGoogleR46(unittest.TestCase):
    def test_tax_and_fee_posting(self):
        lines,earned,net=order_lines(None,BASE,0,START,END,HALF)
        self.assertEqual((earned,net),(32500,55000))
        self.assertEqual(bal(lines,'tax_payable'),0)
        self.assertIn(('provider_clearing',5000,0),lines)
        self.assertEqual(bal(lines,'processing_expense'),10000)
        self.assertEqual(bal(lines,'provider_clearing'),55000)
        self.assertEqual(bal(lines,'deferred_revenue'),-32500)
        balanced_posting(lines+bank_lines(net,net))
    def test_pre_initial_partial_refund(self):
        lines,earned,net=order_lines(None,PART,0,START,END,HALF)
        self.assertEqual((earned,net),(16250,27500))
        self.assertEqual(bal(lines,'processing_expense'),5000)
        self.assertEqual(bal(lines,'tax_payable'),0)
        self.assertEqual(bal(lines,'provider_clearing'),net)
        self.assertEqual(bal(lines,'subscription_revenue'),-16250)
    def test_pre_initial_full_refund_zero_bank(self):
        lines,earned,net=order_lines(None,FULL,0,START,END,END)
        self.assertEqual((earned,net),(0,0));self.assertEqual(bank_lines(net,0),[])
        for account in ('provider_clearing','deferred_revenue','processing_expense','subscription_revenue','tax_payable'):
            self.assertEqual(bal(lines,account),0)
        balanced_posting(lines)
    def test_refund_after_earned_and_negative_batch(self):
        lines,target,net=order_lines(BASE,PART,65000,START,END,END)
        self.assertEqual((target,net),(32500,-27500));self.assertEqual(bal(lines,'subscription_revenue'),32500)
        self.assertEqual(bal(lines,'processing_expense'),-5000)
        bank=bank_lines(net,-27500);self.assertEqual(bank,[('provider_clearing',27500,0),('bank',0,27500)])
        self.assertEqual(bal(lines+bank,'provider_clearing'),0);balanced_posting(lines+bank)
    def test_new_charge_offsets_prior_refund(self):
        a,_,n=order_lines(None,PART,0,START,END,HALF);b,_,m=order_lines(BASE,PART,32500,START,END,HALF)
        self.assertEqual(n+m,0);self.assertEqual(bank_lines(n+m,0),[]);balanced_posting(a+b)
    def test_delayed_fee_credit(self):
        before=dict(PART,fee_credit_kobo=0,net_kobo=22500)
        lines,earned,net=order_lines(before,PART,16250,START,END,HALF)
        self.assertEqual((earned,net),(16250,5000));self.assertEqual(bal(lines,'processing_expense'),-5000)
    def test_proration_odd_minor_units_and_short_service(self):
        before=dict(gross_kobo=101,tax_kobo=1,fee_kobo=0,refund_kobo=0,refund_tax_kobo=0,fee_credit_kobo=0,net_kobo=100)
        end=START+timedelta(seconds=3)
        for secs,expect in ((-1,0),(1,33),(2,66),(4,100)):
            with self.subTest(secs=secs):self.assertEqual(order_lines(None,before,0,START,end,START+timedelta(seconds=secs))[1],expect)
    def test_reject_missing_or_inconsistent_amounts(self):
        for p in (dict(BASE,net_kobo=1),dict(BASE,tax_kobo=None),dict(BASE,fee_kobo=True),dict(BASE,refund_tax_kobo=1),dict(BASE,fee_credit_kobo=1),dict(FULL,refund_tax_kobo=0),dict(BASE,fee_kobo=66000),dict(BASE,net_kobo=-1)):
            with self.subTest(p=p),self.assertRaises(ValueError):snapshot(p)
    def test_replay_and_stale_rejected(self):
        for a,b in ((BASE,BASE),(PART,BASE),(BASE,dict(PART,fee_kobo=9000,net_kobo=28500))):
            with self.subTest(a=a,b=b),self.assertRaises(ValueError):transitions(a,b)
    def test_wrong_bank_and_recognition_rejected(self):
        for a,b in ((-10,10),(0,1),(True,1),(1.0,1)):
            with self.subTest(a=a,b=b),self.assertRaises(ValueError):bank_lines(a,b)
        with self.assertRaises(ValueError):order_lines(BASE,PART,65001,START,END,END)
        with self.assertRaises(ValueError):order_lines(None,BASE,0,END,START,HALF)
    def test_retained_tax_exclusive(self):self.assertEqual((retained(BASE),retained(PART),retained(FULL)),(65000,32500,0))
