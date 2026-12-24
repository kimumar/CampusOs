"""Pure regression tests for staged academic recovery; no database or API."""
import unittest
from datetime import date
from .academic_intelligence05611 import build_exam_rescue_plan, score_topic

class AcademicRecoveryBoundaries(unittest.TestCase):
    today = date(2026, 12, 6)

    def plan(self, minutes, **kwargs):
        topic = {'topic': 'A', 'exam_date': '2026-12-10', 'estimated_minutes': minutes} | kwargs
        return build_exam_rescue_plan([topic], daily_available_minutes=60, today=self.today)

    def test_unknown_mastery_is_not_zero(self):
        result = self.plan(45)
        topic = result['topics'][0]
        self.assertIsNone(topic['mastery_percent'])
        self.assertEqual(topic['priority_components']['knowledge_gap'], 60)
        self.assertEqual(self.plan(45, mastery_percent=0)['topics'][0]['priority_components']['knowledge_gap'], 100)

    def test_strict_date_and_bounded_horizon(self):
        for value in ('2026-12-10garbage', '9999-12-31'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.plan(45, exam_date=value)

    def test_no_subminimum_or_oversize_blocks(self):
        for minutes in range(1, 241):
            with self.subTest(minutes=minutes):
                result = self.plan(minutes)
                blocks = [b for d in result['schedule'] for b in d['blocks']]
                self.assertTrue(all(15 <= b['minutes'] <= 50 for b in blocks))
                self.assertTrue(all(d['total_minutes'] <= 51 for d in result['schedule']))
                self.assertEqual(sum(b['minutes'] for b in blocks), result['scheduled_minutes'])
                self.assertEqual(result['scheduled_minutes'] + result['shortfall_minutes'], minutes)

    def test_avoidable_short_tail_is_split(self):
        for minutes in (51, 55, 64):
            with self.subTest(minutes=minutes):
                self.assertEqual(self.plan(minutes)['shortfall_minutes'], 0)

    def test_tiny_work_is_disclosed_as_shortfall(self):
        result = self.plan(10)
        self.assertEqual(result['scheduled_minutes'], 0)
        self.assertEqual(result['shortfall_minutes'], 10)

    def test_zero_available_time_is_an_honest_shortfall(self):
        for available in (0, 10):
            with self.subTest(available=available):
                result = build_exam_rescue_plan([{'topic': 'A', 'exam_date': '2026-12-10', 'estimated_minutes': 45}], daily_available_minutes=available, today=self.today)
                self.assertEqual(result['scheduled_minutes'], 0)
                self.assertEqual(result['shortfall_minutes'], 45)
                self.assertLessEqual(result['effective_daily_capacity_minutes'], available)
