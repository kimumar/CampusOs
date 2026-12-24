"""Portable tests for the new commercial boundary; native ORM tests are separate."""
import sys, unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from accounts.campaign_rules_r64 import package, campaign_window, transition, funded, PLACEMENTS

class CommercialRules(unittest.TestCase):
    def test_all_approved_campaign_categories(self):
        for kind,placements in PLACEMENTS.items():
            for placement in placements:
                self.assertEqual(package(kind,placement,500000,30,2)['amount_kobo'],500000)
    def test_excluded_revenue_types(self):
        for kind in ('affiliate','licensing','rewarded_ads'):
            with self.assertRaises(ValueError):package(kind,'student_deals',500000,30,2)
    def test_no_intrusive_placements(self):
        for placement in ('login','timetable','smart_notes','study_session','home'):
            with self.assertRaises(ValueError):package('campus_business',placement,500000,30,2)
    def test_integer_and_bounds(self):
        for amount in (0,-1,1.5,True,10**12+1):
            with self.assertRaises(ValueError):package('event','events',amount,30,2)
        for days in (0,366,True):
            with self.assertRaises(ValueError):package('event','events',100,days,2)
        for frequency in (0,11,True):
            with self.assertRaises(ValueError):package('event','events',100,30,frequency)
    def test_schedule(self):
        now=datetime(2027,1,1,tzinfo=timezone.utc)
        self.assertEqual(campaign_window(now,now+timedelta(days=30),30)[0],now.isoformat())
        for a,b in [(now,now),(now,now-timedelta(days=1)),(now,now+timedelta(days=31)),(now.replace(tzinfo=None),now+timedelta(days=1))]:
            with self.assertRaises(ValueError):campaign_window(a,b,30)
    def test_state_machine(self):
        self.assertEqual(transition('submitted','approve'),'approved')
        self.assertEqual(transition('approved','pause'),'paused')
        self.assertEqual(transition('paused','resume'),'approved')
        self.assertEqual(transition('approved','close'),'closed')
        for state in ('closed','rejected','submitted'):
            with self.assertRaises(ValueError):transition(state,'resume')
    def test_exact_verified_funding(self):
        self.assertTrue(funded(required=100,collected=100,refunded=0))
        for collected,refunded in [(0,0),(99,0),(101,0),(100,1)]:
            self.assertFalse(funded(required=100,collected=collected,refunded=refunded))
    def test_no_student_delivery_endpoint(self):
        source=(ROOT/'backend/config/urls.py').read_text()
        self.assertIn('control/commercial/',source)
        self.assertIn('cw_commercial_portal_r64',source)
        self.assertNotIn('api/v1/commercial/campaigns',source)
    def test_same_paid_eligibility_both_providers(self):
        for name in ('commerce_m01.py','google_settlement_m01.py'):
            self.assertIn('qualifying_referrer(ref,binding,mode)',(ROOT/'backend/accounts'/name).read_text())
