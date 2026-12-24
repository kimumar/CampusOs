"""Real deterministic planner behavior. No Django or live service required."""
import random
import unittest
from datetime import date, timedelta
from .academic_m02 import preview
from .academic_intelligence05611 import build_exam_rescue_plan

class AcademicR88(unittest.TestCase):
    today = date(2026, 12, 9)
    def topic(self, id='a', day=3, minutes=60, code='MTH'):
        return dict(id=id, topic=id, exam_date=(self.today+timedelta(days=day)).isoformat(), estimated_minutes=minutes, course_code=code)
    def test_date_specific_capacity(self):
        p=preview({'topics':[self.topic(minutes=60)],'daily_available_minutes':60,'available_minutes_by_date':{'2026-12-09':0,'2026-12-10':30,'2026-12-11':90}},today=self.today)
        cap={x['date']:x for x in p['capacity_by_date']}
        self.assertEqual(cap['2026-12-09']['scheduled_minutes'],0)
        self.assertEqual(cap['2026-12-10']['capacity_minutes'],25)
        self.assertEqual(cap['2026-12-11']['capacity_minutes'],76)
        self.assertEqual(p['scheduled_minutes'],60)
    def test_unavailable_overrides_are_excluded(self):
        p=build_exam_rescue_plan([self.topic(day=1)],today=self.today,daily_available_minutes=60,unavailable_dates=['2026-12-09'],available_minutes_by_date={'2026-12-09':180})
        self.assertEqual(p['scheduled_minutes'],0)
    def test_override_validation(self):
        for x in ([], {'2026-12-09':True}, {'2026-12-09':181}, {'not-a-date':15}, {'2030-01-01':15}, {'2026-12-09':-1}):
            with self.subTest(x=x), self.assertRaises(ValueError):
                build_exam_rescue_plan([self.topic()],today=self.today,daily_available_minutes=60,available_minutes_by_date=x)
    def test_old_override_ignored_on_replan(self):
        p=build_exam_rescue_plan([self.topic()],today=self.today,daily_available_minutes=60,available_minutes_by_date={'2026-12-08':0})
        self.assertEqual(p['available_minutes_by_date'],{})
    def test_no_unusable_tail_if_whole_fits(self):
        p=build_exam_rescue_plan([self.topic(minutes=25,day=2)],today=self.today,daily_available_minutes=30,buffer_percent=0,available_minutes_by_date={'2026-12-09':15,'2026-12-10':30})
        self.assertEqual(p['scheduled_minutes'],25)
        self.assertEqual(p['schedule'][0]['date'],'2026-12-10')
    def test_course_summary_conserves_minutes(self):
        p=build_exam_rescue_plan([self.topic('a',1,120,'MTH'),self.topic('b',3,60,'PHY'),self.topic('c',3,40,'PHY')],today=self.today,daily_available_minutes=60)
        self.assertEqual(sum(x['required_minutes'] for x in p['course_summary']),220)
        self.assertEqual(sum(x['scheduled_minutes'] for x in p['course_summary']),p['scheduled_minutes'])
        self.assertGreater(p['shortfall_minutes'],0)
    def test_randomized_capacity_deadline_and_conservation(self):
        rng=random.Random(88)
        for trial in range(100):
            topics=[self.topic(str(i),rng.randint(1,12),rng.randint(1,240),str(i%3)) for i in range(rng.randint(1,20))]
            overrides={(self.today+timedelta(days=i)).isoformat():rng.randint(0,180) for i in range(12)}
            p=build_exam_rescue_plan(topics,today=self.today,daily_available_minutes=rng.randint(0,180),available_minutes_by_date=overrides)
            caps={c['date']:c['capacity_minutes'] for c in p['capacity_by_date']}
            blocks=[b for d in p['schedule'] for b in d['blocks']]
            self.assertEqual(len({b['block_key'] for b in blocks}),len(blocks))
            self.assertEqual(sum(b['minutes'] for b in blocks),p['scheduled_minutes'])
            self.assertEqual(sum(t['remaining_minutes'] for t in p['unscheduled']),p['shortfall_minutes'])
            self.assertEqual(p['scheduled_minutes']+p['shortfall_minutes'],sum(t['estimated_minutes'] for t in topics))
            for day in p['schedule']:
                self.assertLessEqual(day['total_minutes'],caps[day['date']])
                for b in day['blocks']:
                    self.assertTrue(15<=b['minutes']<=50)
                    self.assertLess(b['scheduled_date'],b['exam_date'])
