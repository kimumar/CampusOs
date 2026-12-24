"""Native staged fixture; no real model or provider calls."""
from unittest.mock import patch
import uuid
from django.contrib.auth import get_user_model
from django.test import TestCase
from accounts.models import AcademicUsageM24
from cwic.chat_service_r161 import reserve,ChatLimit
from rest_framework.test import APIRequestFactory,force_authenticate
from cwic.chat_api_r161 import chat
class ChatNativeR161(TestCase):
    def setUp(self):self.user=get_user_model().objects.create_user('r161-free@example.test',email_verified=True)
    def test_actual_counter_row_and_read_only_status(self):
        with patch('cwic.chat_service_r161.owner',side_effect=lambda u:u),patch('cwic.access056.decisions',return_value={'paid_access':False,'state':'free','features':{'academics':True}}):
            self.assertEqual(reserve(self.user,consume=False)['remaining'],30)
            self.assertFalse(AcademicUsageM24.objects.filter(user=self.user).exists())
            for _ in range(30):reserve(self.user,request_id=str(uuid.uuid4()))
            self.assertEqual(AcademicUsageM24.objects.get(user=self.user,feature='campus_ai_core_r161').amount,30)
            with self.assertRaises(ChatLimit):reserve(self.user,request_id=str(uuid.uuid4()))
    def test_unauthenticated_and_unverified_token_denied(self):
        factory=APIRequestFactory();url='/api/v1/auth/academic/assistant/chat/'
        self.assertIn(chat(factory.get(url)).status_code,(401,403))
        req=factory.get(url);force_authenticate(req,user=self.user)
        with patch('cwic.chat_api_r161.owner',return_value=self.user):self.assertEqual(chat(req).status_code,403)
