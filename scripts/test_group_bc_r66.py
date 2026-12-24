"""Portable requirement-level tests for R66; no provider or Django access."""
import sys, unittest
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.academic_quota_rules_m24 import personal_challenge_cutoff
from accounts.campaign_finance_rules_r65 import project,balances
from accounts.campaign_checkout_rules_r66 import receipt,email_digest
from cwic.policy import balanced_posting

class GroupBC(unittest.TestCase):
    def test_challenge_exact_lagos_expiry(self):
        started=datetime(2026,12,2,18,tzinfo=timezone.utc)
        self.assertGreaterEqual(started,personal_challenge_cutoff(datetime(2026,12,8,22,59,tzinfo=timezone.utc),7))
        self.assertLess(started,personal_challenge_cutoff(datetime(2026,12,8,23,tzinfo=timezone.utc),7))
    def test_provider_gross_net_and_prize_accounting(self):
        ops=[('provider_receive',1000,25),('recognize',700,''),('prize',300,'')]
        self.assertEqual(balances(1000,300,ops)['net_contribution'],675)
        self.assertEqual(balances(1000,300,ops)['deferred'],0)
        for _,lines in project(1000,300,ops):balanced_posting(lines)
        self.assertIn(('bank',975,0),list(project(1000,300,ops))[0][1])
    def test_provider_reject_partial_double_or_impossible_fee(self):
        for ops in [[('provider_receive',400,10)],[('provider_receive',1000,1000)],[('receive',100,''),('provider_receive',1000,10)],[('provider_receive',1000,25),('provider_receive',1000,25)],[('provider_receive',1000,True)]]:
            with self.assertRaises(ValueError):balances(1000,0,ops)
    def test_tax_cost_refund_recovery(self):
        ops=[('receive',1000,''),('tax_assess',100,''),('tax_pay',100,''),('direct_cost',200,''),('recognize',1000,''),('refund',200,'fee'),('tax_recover',50,''),('cost_recover',100,'')]
        s=balances(1000,0,ops);self.assertEqual((s['net_revenue'],s['net_contribution'],s['deferred']),(800,650,0))
        for _,lines in project(1000,0,ops):balanced_posting(lines)
    def test_tax_cost_caps_and_refund_prerequisite(self):
        for ops in [[('tax_pay',1,'')],[('tax_assess',100,''),('tax_pay',101,'')],[('direct_cost',100,''),('cost_recover',50,'')],[('receive',1000,''),('direct_cost',100,''),('refund',100,'fee'),('cost_recover',101,'')]]:
            with self.assertRaises(ValueError):balances(1000,0,ops)
    def fixture(self):
        ref='cwc_'+'a'*32;email='business@example.test';created=datetime(2026,12,8,10,tzinfo=timezone.utc);now=datetime(2026,12,8,11,tzinfo=timezone.utc)
        data={'reference':ref,'status':'success','domain':'live','amount':1000,'currency':'NGN','fees':25,'id':1,'customer':{'email':email},'paid_at':'2026-12-08T10:30:00Z'}
        return data,ref,1000,email_digest(email),created,now
    def test_provider_identity(self):
        data,*args=self.fixture();r=receipt(data,*args);self.assertEqual((r['gross_kobo'],r['fee_kobo']),(1000,25))
        for invalid in [{'domain':'test'},{'reference':'cw_'+'a'*32},{'amount':1001},{'currency':'USD'},{'fees':-1},{'fees':True},{'id':True},{'status':'pending'},{'customer':{'email':'other@example.test'}},{'paid_at':'2026-12-08T12:00:00Z'},{'paid_at':'2026-12-08T09:59:59Z'}]:
            with self.assertRaises(ValueError):receipt({**data,**invalid},*args)
    def test_wired_operations(self):
        view=(ROOT/'backend/accounts/campaign_views_r64.py').read_text();collect=(ROOT/'backend/accounts/commercial_collection_m15.py').read_text()
        for op in ('advance.receive','advance.return_advance','checkout.start','checkout.confirm','noncash.approve','noncash.fulfil'):self.assertIn(op,view)
        for op in ('recognition(row,line,amount,evidence,zero_advance=zero_advance)','existing_journal=journal','state(row)'):self.assertIn(op,collect)

if __name__=='__main__':unittest.main()
