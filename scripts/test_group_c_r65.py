"""Portable direct commercial accounting rules. No Django dependency."""
import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.campaign_finance_rules_r65 import project,balances
from cwic.policy import balanced_posting

class CampaignFinance(unittest.TestCase):
    def test_advance_not_earned(self):
        ops=[('receive',400,'')]
        b=balances(1000,0,ops);self.assertEqual((b['deferred'],b['net_revenue']),(400,0))
        self.assertEqual(list(project(1000,0,ops))[0][1],[('bank',400,0),('deferred_revenue',0,400)])
    def test_partial_then_delivery(self):
        b=balances(1000,0,[('receive',400,''),('receive',600,''),('recognize',1000,'')]);self.assertEqual((b['deferred'],b['net_revenue']),(0,1000))
    def test_prize_pass_through_not_revenue(self):
        ops=[('receive',1000,''),('prize',200,''),('recognize',700,''),('refund',100,'prize')]
        b=balances(1000,300,ops);self.assertEqual((b['deferred'],b['net_revenue'],b['prize_paid'],b['returned']),(0,700,200,100))
        for _,lines in project(1000,300,ops):balanced_posting(lines)
    def test_earned_refund(self):
        b=balances(1000,0,[('receive',1000,''),('recognize',1000,''),('refund',250,'fee')]);self.assertEqual((b['deferred'],b['net_revenue'],b['earned_refund']),(0,750,250))
    def test_partial_advance_refund(self):
        b=balances(1000,300,[('receive',800,''),('refund',100,'prize'),('refund',700,'fee')]);self.assertEqual((b['deferred'],b['net_revenue']),(0,0))
    def test_fee_refund_does_not_erase_reserved_award(self):
        b=balances(1000,300,[('receive',1000,''),('recognize',700,''),('refund',700,'fee'),('prize',300,'')]);self.assertEqual(b['deferred'],0)
    def test_reject_overfund_or_duplicate_recognition(self):
        for ops in [[('receive',1001,'')],[('receive',999,''),('recognize',1000,'')],[('receive',1000,''),('recognize',1000,''),('recognize',1000,'')]]:
            with self.assertRaises(ValueError):balances(1000,0,ops)
    def test_reject_prize_spend_or_refund_over_cap(self):
        for ops in [[('receive',900,''),('prize',200,'')],[('receive',1000,''),('prize',301,'')],[('receive',1000,''),('prize',200,''),('refund',101,'prize')],[('receive',700,''),('refund',1,'prize')]]:
            with self.assertRaises(ValueError):balances(1000,300,ops)
    def test_reject_refund_over_cap_or_refund_then_collect(self):
        for ops in [[('receive',50,''),('refund',51,'fee')],[('receive',50,''),('refund',10,'fee'),('receive',50,'')],[('receive',100,''),('refund',1,'')]]:
            with self.assertRaises(ValueError):balances(100,0,ops)
    def test_bad_input(self):
        for total,prize,ops in [(0,0,[]),(100,100,[]),(100,-1,[]),(True,0,[]),(100,0,[('receive',True,'')]),(100,0,[('receive',0,'')]),(100,0,[('bogus',1,'')])]:
            with self.assertRaises(ValueError):balances(total,prize,ops)
    def test_owner_and_portal_connections(self):
        v=(ROOT/'backend/accounts/campaign_views_r64.py').read_text()
        for op in ('finance.issue','finance.post','finance.approve_award','readiness()','row.payload[\'partner\']!=str(request.user.pk)'):self.assertIn(op,v)
        d=(ROOT/'backend/accounts/campaign_delivery_r65.py').read_text();self.assertIn("payload__viewer=viewer",d);self.assertIn("unit__university_id",d);self.assertIn("svc.delivery_ready",d)
