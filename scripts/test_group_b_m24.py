import unittest, sys
from pathlib import Path
from datetime import datetime, timezone, date
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from accounts.academic_quota_rules_m24 import defaults, validate, window, permits

class GroupBQuotaRules(unittest.TestCase):
    def test_approved_defaults(self):
        d=defaults();self.assertEqual(len(d),23)
        self.assertEqual((d['autopilot'],d['ocr'],d['past_questions'],d['collaboration'],d['exam_rescue']),(2,5,15,2,2))
        self.assertEqual(validate(d),d)
    def test_lagos_boundaries(self):
        t=datetime(2026,12,6,23,tzinfo=timezone.utc)
        self.assertEqual(window('autopilot',t),(date(2026,12,7),date(2026,12,14)))
        self.assertEqual(window('past_questions',t),(date(2026,12,7),date(2026,12,8)))
        t=datetime(2026,12,31,23,tzinfo=timezone.utc)
        self.assertEqual(window('cv_export',t),(date(2027,1,1),date(2027,2,1)))
    def test_limits_and_unlimited(self):
        self.assertTrue(permits(2,1,1));self.assertFalse(permits(2,2,1));self.assertTrue(permits(2,200,1,unlimited=True))
        self.assertFalse(permits(0,0,1))
        for v in (True,-1,1.2):
            with self.assertRaises(ValueError):validate({**defaults(),'ocr':v})
        with self.assertRaises(ValueError):window('active_challenges',datetime.now(timezone.utc))
    def test_missing_keys_rejected(self):
        d=defaults();del d['ocr']
        with self.assertRaises(ValueError):validate(d)
