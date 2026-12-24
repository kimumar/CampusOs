import unittest,uuid
from pathlib import Path
from cwic.chat_router_r161 import route,recovery_request
from scripts.test_m24c_r161 import Turn
class RecoveryRoute(unittest.TestCase):
 def test_review_scope(self):
  for q in ['Review my academic recovery','Check my academic weaknesses for PHY 101','I did bad in PHY 101 test today','I am falling behind']:
   self.assertTrue(recovery_request(q))
  for q in ['Review another student’s academic recovery','Explain academic recovery','Review my academic recovery and change grades']:
   self.assertFalse(recovery_request(q))
  self.assertEqual(route('Review my academic recovery')['intent'],'mastery')
  self.assertFalse(route('I did bad in PHY 101 test today').get('academic_generation',False))
class RecoveryTurn(Turn):
 def test_recovery_no_model_even_with_excerpt(self):
  from cwic import chat_service_r161 as service
  for mode in ['auto','explain','practice','assess','visual']:
   with self.assertRaisesRegex(ValueError,'local academic recovery'):
    service.turn(self.u,{'action':'generate','question':'Review my academic recovery','excerpt':'private grade record','mode':mode,'consent':True},lambda:True,lambda:True,request_id=str(uuid.uuid4()))
  self.reserve.assert_not_called();self.g.run_paid.assert_not_called()
 def test_read_only_route(self):
  from dataclasses import replace
  self.auth=replace(self.auth,features=self.auth.features|{'academic_coach'})
  r=self.ask('Review my academic recovery');self.assertFalse(r['generated']);self.g.run_paid.assert_not_called();self.reserve.assert_called_once()
