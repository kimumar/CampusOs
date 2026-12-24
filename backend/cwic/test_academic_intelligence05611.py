import unittest
from datetime import date
from .academic_intelligence05611 import (
    build_exam_rescue_plan, score_topic, default_30_day_tasks,
    evaluate_challenge_day, challenge_award_status, next_review_interval,
)

class ExamRescueTests(unittest.TestCase):
    def test_higher_gap_and_urgency_increase_priority(self):
        today=date(2026,12,5)
        low={'topic':'A','exam_date':'2026-12-25','difficulty':2,'mastery_percent':80,'credit_units':2,'historical_recurrence_percent':0}
        high={'topic':'B','exam_date':'2026-12-08','difficulty':5,'mastery_percent':10,'credit_units':4,'historical_recurrence_percent':80,'revision_overdue':True}
        self.assertGreater(score_topic(high,today=today,max_credit_units=4)[0],score_topic(low,today=today,max_credit_units=4)[0])

    def test_plan_respects_exam_deadlines_and_capacity(self):
        result=build_exam_rescue_plan([
            {'id':'a','topic':'Thermodynamics','course_code':'MEE301','exam_date':'2026-12-10','estimated_minutes':120,'mastery_percent':20},
            {'id':'b','topic':'Fluid mechanics','course_code':'MEE302','exam_date':'2026-12-12','estimated_minutes':90,'mastery_percent':50},
        ],daily_available_minutes=60,today=date(2026,12,5))
        self.assertLessEqual(result['scheduled_minutes'],5*51)
        for day in result['schedule']:
            self.assertLessEqual(day['total_minutes'],51)
            for block in day['blocks']:
                self.assertLess(block['scheduled_date'],block['exam_date'])
        self.assertEqual(result['shortfall_minutes'],result['total_required_minutes']-result['scheduled_minutes'])

    def test_past_exam_is_reported_not_scheduled(self):
        result=build_exam_rescue_plan([{'topic':'Old','exam_date':'2026-12-04','estimated_minutes':45}],daily_available_minutes=60,today=date(2026,12,5))
        self.assertEqual(result['scheduled_minutes'],0)
        self.assertEqual(result['unscheduled'][0]['remaining_minutes'],45)

    def test_unavailable_dates_are_respected(self):
        result=build_exam_rescue_plan([{'topic':'A','exam_date':'2026-12-09','estimated_minutes':45}],daily_available_minutes=60,today=date(2026,12,5),unavailable_dates=['2026-12-05','2026-12-06','2026-12-07','2026-12-08'])
        self.assertEqual(result['scheduled_minutes'],0)
        self.assertEqual(result['shortfall_minutes'],45)

    def test_historical_recurrence_requires_a_traceable_source(self):
        with self.assertRaises(ValueError):
            build_exam_rescue_plan([{'topic':'A','exam_date':'2026-12-10','historical_recurrence_percent':60}],daily_available_minutes=60,today=date(2026,12,5))
        result=build_exam_rescue_plan([{'topic':'A','exam_date':'2026-12-10','historical_recurrence_percent':60,'recurrence_source':'Verified past papers 2021–2025'}],daily_available_minutes=60,today=date(2026,12,5))
        self.assertEqual(result['topics'][0]['recurrence_source'],'Verified past papers 2021–2025')

    def test_rejects_invalid_or_duplicate_topics(self):
        with self.assertRaises(ValueError):build_exam_rescue_plan([],daily_available_minutes=60)
        with self.assertRaises(ValueError):build_exam_rescue_plan([{'id':'x','topic':'A','exam_date':'2026-12-10'},{'id':'x','topic':'B','exam_date':'2026-12-10'}],daily_available_minutes=60,today=date(2026,12,5))

class ChallengeTests(unittest.TestCase):
    def test_default_challenge_has_30_days_and_three_tasks(self):
        rows=default_30_day_tasks()
        self.assertEqual(len(rows),30)
        self.assertTrue(all(len(row['tasks'])==3 for row in rows))

    def test_app_evidence_is_distinguished_from_reflection(self):
        day=default_30_day_tasks()[0]['tasks']
        result=evaluate_challenge_day(day,['study_25','recall_1','reflection'],study_minutes=25,recall_count=1,reflection_done=True)
        self.assertEqual(result['points'],3)
        self.assertEqual(result['app_recorded_tasks'],2)
        self.assertEqual(result['self_reported_tasks'],1)
        self.assertTrue(result['day_completed'])

    def test_reflection_is_not_credited_without_a_submitted_reflection(self):
        day=default_30_day_tasks()[0]['tasks']
        result=evaluate_challenge_day(day,['reflection'],reflection_done=False)
        self.assertEqual(result['points'],0)
        self.assertFalse(result['day_completed'])

    def test_insufficient_activity_does_not_earn_app_recorded_points(self):
        day=default_30_day_tasks()[0]['tasks']
        result=evaluate_challenge_day(day,['study_25','recall_1'],study_minutes=10,recall_count=0)
        self.assertEqual(result['points'],0)
        self.assertFalse(result['day_completed'])

    def test_award_threshold_is_24_of_30(self):
        self.assertFalse(challenge_award_status(23,ended=True)['eligible'])
        self.assertTrue(challenge_award_status(24,ended=True)['eligible'])
        self.assertFalse(challenge_award_status(30,ended=False)['eligible'])

class MistakeBankTests(unittest.TestCase):
    def test_spaced_intervals(self):
        self.assertEqual(next_review_interval('Again',14,3),(1,0))
        self.assertEqual(next_review_interval('Hard',4,1),(5,2))
        self.assertEqual(next_review_interval('Good',4,1),(8,2))
        self.assertEqual(next_review_interval('Easy',4,1),(10,2))
        self.assertEqual(next_review_interval('Easy',60,5),(60,6))

if __name__=='__main__':unittest.main()
