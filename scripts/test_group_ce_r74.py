"""Portable rules and source-boundary checks for R74. Not a substitute for ORM tests."""
import sys,unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from accounts.split_case_rules_r74 import portion,remaining
from accounts.netted_rules_r73 import parse,review_link
from accounts.employer_rules_r74 import publication_terms
from accounts.campaign_settlement_rules_r67 import batch_lines
from accounts.provider_deduction_rules_r72 import exact_deductions
from cwic.policy import balanced_posting

class GroupCE74(unittest.TestCase):
    def test_split_case_cap_and_remainder(self):
        self.assertEqual(portion(1000,[],350),350)
        self.assertEqual(remaining(1000,[(1,350)]),650)
        self.assertEqual(portion(1000,[(1,350)],650),650)
        self.assertEqual(remaining(1000,[(1,350),(2,650)]),0)
        for rows,amount in [([(1,350)],None), ([(1,350)],651), ([(1,350),(1,10)],1), ([(1,1001)],1),([],0),([],True)]:
            with self.assertRaises(ValueError):portion(1000,rows,amount)
    def test_legacy_and_split_parser(self):
        a='a'*64;b='b'*64
        self.assertNotIn('requested_amount',parse(f'1,subscription,{a},-')[0])
        self.assertEqual(parse(f'1,subscription,{a},-,250')[0]['requested_amount'],250)
        self.assertEqual(parse(f'2,m15,{b},1:250;2:100,350')[0]['parts'],[[1,250],[2,100]])
        for n in ['0','-1','1.5','01','']:
            with self.assertRaises(ValueError):parse(f'1,subscription,{a},-,{n}')
    def test_partial_bank_batches(self):
        for ident,amount in [(1,300),(2,700)]:
            snap={'id':ident,'gross':2000,'fee':20,'net':1980-amount,'deducted':amount}
            self.assertTrue(exact_deductions(snap,[review_link('refund',1,ident,amount)]))
            balanced_posting(batch_lines(1980-amount,[('a',2000,20)],amount))
        self.assertEqual(remaining(1000,[(1,300),(2,700)]),0)
    def test_vacancy_terms(self):
        now=datetime(2026,12,9,tzinfo=timezone.utc);end=now+timedelta(days=30)
        self.assertTrue(publication_terms('remote','','potential','undisclosed',end,now,['Lagos']))
        self.assertTrue(publication_terms('onsite','Lagos','confirmed','paid',end,now,['Lagos']))
        for args in [('remote','Lagos','potential','paid',end),('onsite','Lagos','potential','paid',end),('remote','','excluded','paid',end),('remote','','confirmed','unpaid',end),('remote','','confirmed','paid',now),('remote','','confirmed','paid',now+timedelta(days=91))]:
            with self.assertRaises(ValueError):publication_terms(*args,now,['Lagos'])
    def test_source_guards(self):
        def src(p):return (ROOT/p).read_text()
        self.assertIn('portion(',src('backend/accounts/netted_cases_r73.py'))
        self.assertIn('portion(',src('backend/accounts/campaign_deductions_r68.py'))
        self.assertIn('CW_GROUP_E_RELEASE_ACCEPTED',src('backend/accounts/employer_publication_r74.py'))
        self.assertIn('premium_eligible(user)',src('backend/accounts/recruitment_delivery_r74.py'))
        self.assertIn('def promotion_click',src('backend/campus_gigs/views.py'))
        self.assertIn('promotion-click/',src('mobile/lib/screens/campus_gigs_screen.dart'))
        self.assertIn('def withdraw',src('backend/accounts/employer_intake_r73.py'))
        self.assertIn('remaining(total,parts)',src('backend/accounts/case_progress_r74.py'))
if __name__=='__main__':unittest.main()
