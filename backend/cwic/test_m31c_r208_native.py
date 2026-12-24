"""Staged native acceptance of deterministic conversation; no provider activation."""
import uuid
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from cwic.chat_service_r161 import turn
from cwic.ai_quota_m25b import core_status,QuotaReplay
from cwic.assistant_contract_r136 import Authority

class ConversationalLogicalNative(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user(email='m31c-a@example.test',email_verified=True)
        self.other=get_user_model().objects.create_user(email='m31c-b@example.test',email_verified=True)
    def test_social_and_calculation_use_real_account_counter(self):
        def ask(u,q,key):return turn(u,{'action':'ask','question':q,'previous':None},lambda:True,lambda:False,request_id=key)
        def auth(u):return Authority(str(u.pk),str(u.browser_security_epoch),frozenset({'guidance'}))
        with patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.chat_service_r161.authority',side_effect=auth),patch('cwic.academic_assistant_views_r90.run_paid') as inference:
            key=str(uuid.uuid4());r=ask(self.user,'Hello',key)
            self.assertFalse(r['generated']);self.assertEqual(core_status(self.user)['used'],1)
            with self.assertRaises(QuotaReplay):ask(self.user,'Hello',key)
            self.assertIn('Result: 42',ask(self.user,'calculate 6 * 7',str(uuid.uuid4()))['answer'])
            self.assertEqual(core_status(self.user)['used'],2);self.assertEqual(core_status(self.other)['used'],0);inference.assert_not_called()
    def test_unknown_subject_without_consent_does_not_reserve_or_infer(self):
        with patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.academic_assistant_views_r90.run_paid') as inference:
            r=turn(self.user,{'action':'ask','question':'Explain photosynthesis','previous':None},lambda:True,lambda:False,request_id=str(uuid.uuid4()))
            self.assertTrue(r['generation_offer']);self.assertFalse(r['generated']);self.assertEqual(core_status(self.user)['used'],0);inference.assert_not_called()
