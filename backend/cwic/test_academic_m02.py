from datetime import date
import unittest
from .academic_m02 import preview


class PreviewTests(unittest.TestCase):
    today = date(2026, 12, 6)

    def data(self):
        return {'daily_available_minutes':90,'topics':[{'id':'topic-1','topic':'Dynamics','exam_date':'2026-12-10','estimated_minutes':90}]}

    def test_actual_planning_integration(self):
        r=preview(self.data(),today=self.today)
        self.assertEqual(r['scheduled_minutes'],90)
        self.assertEqual(r['shortfall_minutes'],0)
        self.assertTrue(all(d['date']<'2026-12-10' for d in r['schedule']))

    def test_missing_and_malformed(self):
        for p in (None,[],{}, {'topics':[None]}, {'topics':[]}, {'topics':['a']}):
            with self.subTest(p=p), self.assertRaises(ValueError):preview(p,today=self.today)

    def test_capacity_and_bounds(self):
        for n in (-1,181,True,1.1):
            with self.subTest(n=n), self.assertRaises(ValueError):preview({**self.data(),'daily_available_minutes':n},today=self.today)

    def test_no_invented_mastery_or_recurrence(self):
        p=self.data();p['topics'][0].update(mastery_percent=0,historical_recurrence_percent=99,recurrence_source='unverified',revision_overdue=True)
        t=preview(p,today=self.today)['topics'][0]
        self.assertIsNone(t['mastery_percent']);self.assertEqual(t['historical_recurrence_percent'],0);self.assertFalse(t['revision_overdue'])

    def test_replan_small_tail_reported(self):
        p=self.data();p['topics'][0]['estimated_minutes']=8
        r=preview(p,today=self.today);self.assertEqual(r['shortfall_minutes'],8)

    def test_unavailable_days(self):
        p=self.data();p['unavailable_dates']=['2026-12-06','2026-12-07','2026-12-08','2026-12-09']
        self.assertEqual(preview(p,today=self.today)['shortfall_minutes'],90)
        p['unavailable_dates']=['2026-12-06']*367
        with self.assertRaises(ValueError):preview(p,today=self.today)

    def test_duplicate_topics(self):
        p=self.data();p['topics']*=2
        with self.assertRaises(ValueError):preview(p,today=self.today)

    def test_too_many_topics(self):
        p=self.data();p['topics']*=101
        with self.assertRaises(ValueError):preview(p,today=self.today)
