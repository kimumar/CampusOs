import unittest
from cwic.capacity_rules_m27b import DEFAULT,TARGET_DEFAULT,TARGET_REVISION,stored_targets,validated_targets,validated,require_publishable,lane_allowed
from cwic.reuse_rules_m35b import binding,issue,verify,eligible_result
from test_m35b_reuse import DATA,RESULT,SECRET,NOW,ID,POLICY
class M50C(unittest.TestCase):
 def test_proposal_not_active(self):
  self.assertEqual([DEFAULT[k] for k in ('core_free','promo_daily','promo_monthly','core_plus','plus_daily','plus_monthly')],[30,0,0,150,10,200]);self.assertEqual([TARGET_DEFAULT[k] for k in ('core_plus','plus_daily','plus_monthly')],[500,5,100]);self.assertEqual(stored_targets({**TARGET_DEFAULT,'core_plus':300,'plus_daily':25,'plus_monthly':500}),TARGET_DEFAULT);self.assertEqual(stored_targets({**TARGET_DEFAULT,'core_plus':400},TARGET_REVISION)['core_plus'],400)
  with self.assertRaises(ValueError):validated_targets({**TARGET_DEFAULT,'plus_daily':10})
 def test_historical_free_allowance_read_but_never_reactivated(self):
  old={**DEFAULT,'free_promo':True,'promo_daily':1,'promo_monthly':3};self.assertEqual(validated(old),DEFAULT);self.assertFalse(lane_allowed(old,'free_promo'));self.assertEqual(require_publishable(DEFAULT),DEFAULT)
  with self.assertRaises(ValueError):require_publishable(old)
 def test_reuse_version_and_policy(self):
  def b(data=DATA,rev=2):return binding('a','e','chat','paid_academic',POLICY,data,rev)
  tok=issue(SECRET,b(),ID,RESULT,NOW);self.assertTrue(tok);self.assertEqual(b({**DATA,'question':'Give  1 arithmetic practice question'}),b());verify(SECRET,b(),tok,NOW)
  for scope,token in ((b(rev=3),tok),(b(),tok.replace('m50c3','m35b1'))):
   with self.assertRaises(ValueError):verify(SECRET,scope,token,NOW)
 def test_false_keys_and_added_claims(self):
  self.assertTrue(eligible_result(RESULT));self.assertFalse(eligible_result({**RESULT,'answer':RESULT['answer']+'\nExtra fact'}));self.assertFalse(eligible_result({**RESULT,'practice_items':[{**RESULT['practice_items'][0],'answer':'7'}]}))
if __name__=='__main__':unittest.main()
