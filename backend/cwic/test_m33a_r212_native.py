"""Synthetic ORM fixture: resolved algebra/statistics/matrix requests keep existing online quota and never infer."""
import uuid
from unittest.mock import patch
from django.test import TransactionTestCase
from cwic.test_m25b_r164_native import M25BQuotaNativeR164 as Fixtures
from cwic.chat_service_r161 import turn
from cwic.ai_quota_m25b import core_status,generation_status,QuotaReplay

class AlgebraNative(TransactionTestCase):
    setUp=Fixtures.setUp
    def test_online_algebra_uses_existing_core_and_no_generation(self):
        with patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.academic_assistant_views_r90.run_paid') as model:
            for user in (self.free,self.plus):
                for question,expected in [('solve x^2-5*x+6=0','x = 2, 3'),('sample variance of 1,2,3','sample variance: 1'),('matrix determinant [[1,2],[3,4]]','determinant: -2')]:
                    key=str(uuid.uuid4());data={'action':'ask','question':question,'previous':None,'consent':True}
                    r=turn(user,data,lambda:True,lambda:True,request_id=key);self.assertIn(expected,r['answer']);self.assertFalse(r['generated'])
                    with self.assertRaises(QuotaReplay):turn(user,data,lambda:True,lambda:True,request_id=key)
                self.assertEqual(core_status(user)['used'],3);self.assertEqual(generation_status(user)['daily_used'],0);self.assertEqual(generation_status(user)['monthly_used'],0)
            model.assert_not_called()
