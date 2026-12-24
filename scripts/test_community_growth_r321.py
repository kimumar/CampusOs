import importlib.util,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]/'backend/accounts/community_growth_rules_m48c.py'
spec=importlib.util.spec_from_file_location('rules',P);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class GrowthReportTests(unittest.TestCase):
    def test_observed(self):
        self.assertEqual(m.activity_breakdown(10,6,3),{'eligible_accounts':10,'consented_accounts':6,'observed_accounts':3,'consented_without_recent_record':3,'activity_unknown':4,'observed_percent_of_consented':50.0})
    def test_zero_denominator(self):self.assertIsNone(m.activity_breakdown(5,0,0)['observed_percent_of_consented'])
    def test_unknown_not_inactive(self):self.assertEqual(m.activity_breakdown(10,0,0)['activity_unknown'],10)
    def test_invalid(self):
        for args in [(1,2,1),(1,1,2),(1,-1,0),(True,1,1),(2,1,1.0)]:
            with self.subTest(args=args),self.assertRaises(ValueError):m.activity_breakdown(*args)
if __name__=='__main__':unittest.main()
