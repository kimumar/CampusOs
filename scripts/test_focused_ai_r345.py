import unittest
from cwic.chat_router_r161 import focused_local_request,route
from cwic.tutor_rules_r181 import general_request
class FocusedLocal(unittest.TestCase):
 def test_protected(self):
  for q in ('summarise federalism from my notes','summarise my notes','What do my notes say about federalism?','What is sovereignty according to my lecture notes?','prefer brief explanations','reset explanation preference','explain that in more detail','make that shorter'):
   with self.subTest(q=q):
    self.assertTrue(focused_local_request(q));self.assertIn('local topic summary',route(q)['text'])
    for plus in (True,False):
     with self.assertRaises(ValueError):general_request({'excerpt':'','question':q,'consent':True,'mode':'explain'},plus=plus)
 def test_public_unaffected(self):
  self.assertFalse(focused_local_request('Explain federalism'));self.assertEqual(general_request({'excerpt':'','question':'Explain federalism','consent':True,'mode':'explain'},plus=True),('Explain federalism','explain'))
if __name__=='__main__':unittest.main()
