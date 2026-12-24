import unittest
from datetime import date,timedelta
from .remote_enforcement_rules_r36 import route_feature,required_legal_keys,ACADEMIC_SWITCHES
from .report_history_rules_r36 import older_weeks,commercial_evidence

class ClosureRulesR36(unittest.TestCase):
    def test_online_features_and_recovery_exemptions(self):
        self.assertEqual(route_feature('/api/v1/auth/academic/exam-rescue/'), 'exam_rescue')
        self.assertEqual(route_feature('/api/v1/cwic/circles/1/posts/'), 'circles')
        self.assertEqual(required_legal_keys('/api/v1/gigs/list/'), {'terms','privacy','campus-gigs-disclaimer'})
        for path in ['/api/v1/auth/policies/','/api/v1/cwic/privacy/','/api/v1/cwic/connect/membership/','/api/v1/cwic/connect/1/report/','/api/v1/auth/commerce/play/verify/','/api/v1/gigs/access/']:
            self.assertFalse(required_legal_keys(path),path)
        self.assertEqual(len(ACADEMIC_SWITCHES),13)
    def test_new_checkout_requires_current_terms(self):
        self.assertEqual(required_legal_keys('/api/v1/auth/commerce/play/reserve/'),{'terms','privacy','subscription-refund'})
    def test_rotation_reaches_oldest_and_wraps(self):
        latest=date(2026,12,7); earliest=latest-timedelta(weeks=30); cursor=''; seen=[]
        for _ in range(7):
            batch,cursor=older_weeks(latest,earliest,cursor)
            seen.extend(batch)
        self.assertEqual(seen,[latest-timedelta(weeks=i) for i in range(4,31)])
        self.assertEqual(older_weeks(latest,earliest,cursor)[0][0],latest-timedelta(weeks=4))
    def test_no_old_weeks_and_corrupt_cursor(self):
        latest=date(2026,12,7)
        self.assertEqual(older_weeks(latest,latest,'bad'),([], ''))
        self.assertEqual(older_weeks(latest,latest-timedelta(weeks=5),'bad')[0], [latest-timedelta(weeks=4),latest-timedelta(weeks=5)])
    def test_refund_projection_preserves_original_amounts(self):
        v=commercial_evidence(1000,400,100,200,100,40)
        self.assertEqual((v['gross_kobo'],v['retained_gross_kobo'],v['retained_commission_kobo']),(1000,600,60))
        for vals in [(100,101,0,0,0,0),(100,0,80,30,0,0),(100,0,0,0,10,11),(100,0,0,0,True,0)]:
            with self.assertRaises(ValueError):commercial_evidence(*vals)
