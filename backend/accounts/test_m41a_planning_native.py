from unittest.mock import patch
from .test_m23b_r156_native import PlanningNativeR156
class PersonalizedPlanningNative(PlanningNativeR156):
 def test_cgpa_entitlement_changes_witness(self):
  data=self.form()
  with patch('accounts.planning_web_r156.permits_feature_content',side_effect=lambda u,f:f!='cgpa'),patch('accounts.planning_web_r156.consume') as quota:
   ctx=self.client.get(self.url+'?context=1',secure=True).json()
   self.assertFalse(ctx['cgpa_allowed']);self.assertNotEqual(ctx['witness'],data['witness'])
   self.assertEqual(self.client.post(self.url,data,secure=True).status_code,409);quota.assert_not_called()
