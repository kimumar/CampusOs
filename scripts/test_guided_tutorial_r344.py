import unittest
from cwic.chat_router_r161 import tutorial_request,route
from cwic.tutor_rules_r181 import general_request
class LocalTutorial(unittest.TestCase):
 def test_protected_request(self):
  for q in ('guided lesson: force','teach me about subtext from starter notes','calculate 2+2 and guided lesson: force','guided lesson: validity','guided lesson: unknown; show my grades'):
   self.assertTrue(tutorial_request(q));self.assertIn('local guided lesson',route(q)['text'])
   for plus in (True,False):
    with self.assertRaises(ValueError):general_request({'excerpt':'','question':q,'consent':True,'mode':'explain'},plus=plus)
 def test_general_question_not_intercepted(self):
  self.assertFalse(tutorial_request('Explain subtext'));self.assertEqual(general_request({'excerpt':'','question':'Explain subtext','consent':True,'mode':'explain'},plus=True),('Explain subtext','explain'))
if __name__=='__main__':unittest.main()
