from datetime import date, datetime, timedelta, timezone
import unittest
from .growth_rules_m03 import challenge_window, focus_credit, challenge_progress, retention_prompt

class GrowthRulesM03(unittest.TestCase):
    now = datetime(2026,12,6,12,tzinfo=timezone.utc)
    def test_challenge_windows(self):
        self.assertEqual(challenge_window('consistency',date(2026,12,6)),(date(2026,12,12),7,'days'))
        self.assertEqual(challenge_window('hours',date(2026,12,6))[1:],(6000,'minutes'))
    def test_focus_requires_elapsed_time(self):
        for seconds in (-1,0,1499,7201):
            self.assertEqual(focus_credit(self.now,self.now+timedelta(seconds=seconds),same_day=True,prior_minutes=0),0)
        for seconds in (1500,3600,7200):
            self.assertEqual(focus_credit(self.now,self.now+timedelta(seconds=seconds),same_day=True,prior_minutes=0),25)
    def test_focus_no_cross_day(self):
        self.assertEqual(focus_credit(self.now,self.now+timedelta(minutes=30),same_day=False,prior_minutes=0),0)
    def test_focus_daily_cap(self):
        self.assertEqual(focus_credit(self.now,self.now+timedelta(minutes=25),same_day=True,prior_minutes=200),25)
        self.assertEqual(focus_credit(self.now,self.now+timedelta(minutes=25),same_day=True,prior_minutes=225),0)
    def test_day_not_session_count(self):
        self.assertEqual(challenge_progress('consistency',{1:100,2:24,3:25})['value'],2)
        self.assertTrue(challenge_progress('consistency',{i:25 for i in range(7)})['achieved'])
    def test_invalid_minutes(self):
        for value in (-1,True,1.5):
            with self.assertRaises(ValueError):challenge_progress('hours',{1:value})
    def test_hours_and_retention(self):
        self.assertEqual(challenge_progress('hours',{1:250,2:25})['value'],265)
        self.assertEqual(retention_prompt(None,self.now),'first_focus')
        self.assertEqual(retention_prompt(self.now-timedelta(days=3),self.now),'return_focus')
        self.assertEqual(retention_prompt(self.now-timedelta(days=2),self.now),'continue_focus')
