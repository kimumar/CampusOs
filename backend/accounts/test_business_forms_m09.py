import unittest
from .business_forms_m09 import editor,parse_editor,exact_hundred
from .business_rules_m09 import defaults

class EditorRules(unittest.TestCase):
    def payload(self,p):return {f['key']:('yes' if f['kind']=='checkbox' else f['value']) for f in editor(p) if f['kind']!='checkbox' or f['value']}
    def test_round_trip(self):self.assertEqual(parse_editor(self.payload(defaults())),defaults())
    def test_edit_exact(self):
        data=self.payload(defaults());data['campus_share_bps']='8.25';data['monthly_price_kobo']='1250.00';data['minimum_payout_kobo']='1500';result=parse_editor(data)
        self.assertEqual((result['campus_share_bps'],result['monthly_price_kobo'],result['minimum_payout_kobo']),(825,125000,150000))
    def test_reject_overprecision(self):
        for val in ('1.001','1e3','-1','NaN','Infinity','1,000'):
            with self.subTest(val=val),self.assertRaises(ValueError):exact_hundred(val)
    def test_invalid_distribution(self):
        data=self.payload(defaults());data['role_share_bps__lead']='31'
        with self.assertRaises(ValueError):parse_editor(data)
