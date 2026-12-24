import unittest
from cwic.chat_router_r161 import route, scoped_plan_request
from cwic.tutor_rules_r181 import general_request
class ScopedPlanGuard(unittest.TestCase):
 def test_explicit_course_scoped_plan_stays_local(self):
  for q in ('study tomorrow for 60 minutes from 08:00 to 12:00 for PHY 101','calculate 2+2 and study today for 30 minutes for PHY101','study tomorrow for 999 minutes for PHY101'):
   self.assertTrue(scoped_plan_request(q));self.assertNotIn('tool',route(q));self.assertNotIn('composed_steps',route(q));self.assertIn('No all-course plan',route(q)['text'])
   for plus in (False,True):
    with self.assertRaises(ValueError):general_request({'question':q,'excerpt':'','consent':True,'mode':'explain'},plus=plus)
 def test_non_private_academic_question_not_intercepted(self):
  self.assertFalse(scoped_plan_request('Explain principles of study planning for university students.'))
  self.assertFalse(scoped_plan_request('Study tomorrow for 45 minutes'))
if __name__=='__main__':unittest.main()
