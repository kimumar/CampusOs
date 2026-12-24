import unittest
from cwic.chat_router_r161 import route, personal_plan_request
from cwic.tutor_rules_r181 import general_request
class PersonalizedPlanning(unittest.TestCase):
 def test_exact_intent(self):
  self.assertTrue(personal_plan_request('Create my personalized study plan for tomorrow using my CGPA goal for 60 minutes.'))
  r=route('Create my personalized study plan for tomorrow using my CGPA goal for 60 minutes.')
  self.assertEqual(r['intent'],'tomorrow');self.assertEqual(r['args']['minutes'],60)
  self.assertEqual(route('Review my revision plan')['intent'],'autopilot')
 def test_bad_duration_or_unrelated(self):
  self.assertNotIn('tool',route('Plan my study for 999 minutes'))
  self.assertFalse(personal_plan_request('Explain study planning for university students'))
  self.assertFalse(personal_plan_request('Plan another student’s study'))
 def test_no_generation(self):
  for plus in (False,True):
   with self.assertRaises(ValueError):general_request({'excerpt':'','question':'Create my personalized study plan','consent':True,'mode':'explain'},plus=plus)
if __name__=='__main__':unittest.main()
