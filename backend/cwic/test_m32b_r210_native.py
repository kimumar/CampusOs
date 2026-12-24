"""Native synthetic ORM cooperation fixture, with real account reservation and no model activation."""
import uuid
from unittest.mock import patch
from django.test import TransactionTestCase, override_settings
from cwic.test_m25b_r164_native import M25BQuotaNativeR164 as Fixtures
from cwic.chat_service_r161 import turn
from cwic.ai_quota_m25b import core_status,generation_status,QuotaReplay
from cwic.inference_budget_r158 import reserve_student_inference
from cwic.assistant_contract_r136 import Authority

class CooperationNative(TransactionTestCase):
    setUp=Fixtures.setUp
    @override_settings(CW_FREE_PROMO_INFERENCE_ENABLED=True)
    def test_offer_handoff_and_shared_atomic_replay(self):
        for user,lane in ((self.plus,'paid_academic'),):
            key=str(uuid.uuid4());data={'action':'ask','question':'Calculate 6 * 7 and explain multiplication','previous':None}
            def synthetic(account,authorize,payload,*,origin,request_id):
                self.assertTrue(authorize());self.assertEqual(payload['question'],'explain multiplication')
                reserve_student_inference(account,{'per_minute':3,'per_day':30},7200,lane,request_id,payload)
                return {'answer':'A synthetic academic draft','evidence':'','source_kind':'general_knowledge','source_sha256':None}
            with patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.feature_gateway_r158.generation_owner',side_effect=lambda u,o:u),patch('cwic.ai_quota_m25b.free_promo_capacity_ready',return_value=True),patch('cwic.academic_assistant_views_r90.run_paid',side_effect=synthetic),patch('accounts.throttle_store_r95.reserve_sliding',return_value=(True,None,1)),patch('cwic.career_ai_r139.paid_demand_locked'),patch('cwic.career_ai_r139.free_promo_priority_locked'),patch('cwic.inference_budget_r158._reserve_global_locked'):
                self.assertTrue(turn(user,data,lambda:True,lambda:True,request_id=key)['generation_offer']);self.assertEqual(core_status(user)['used'],0)
                r=turn(user,{**data,'consent':True},lambda:True,lambda:True,request_id=key);self.assertIn('Result: 42',r['answer']);self.assertTrue(r['generated'])
                with self.assertRaises(QuotaReplay):turn(user,{**data,'consent':True},lambda:True,lambda:True,request_id=key)
                self.assertEqual(core_status(user)['used'],1);self.assertEqual(generation_status(user)['daily_used'],1);self.assertEqual(generation_status(user)['monthly_used'],1)
    def test_deterministic_career_and_denied_no_model(self):
        with patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.chat_service_r161.authority',side_effect=lambda u:Authority(str(u.pk),str(u.browser_security_epoch),frozenset({'gigs','guidance'}))),patch('cwic.chat_service_r161.deterministic',return_value={'kind':'career_results','results':[{'title':'Verified fixture'}]}) as read,patch('cwic.academic_assistant_views_r90.run_paid') as model:
            for user in (self.free,self.plus):
                r=turn(user,{'action':'ask','question':'find engineering jobs','previous':None,'consent':True},lambda:True,lambda:True,request_id=str(uuid.uuid4()));self.assertFalse(r['generated'])
            read.assert_called_once();model.assert_not_called()
