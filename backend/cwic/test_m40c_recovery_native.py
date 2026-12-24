"""Staged native recovery generation guard; no real model/provider calls."""
import uuid
from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth import get_user_model
from cwic.chat_service_r161 import turn
class RecoveryNativeM40C(TestCase):
 def test_recovery_generation_rejected_before_quota(self):
  u=get_user_model().objects.create_user('m40c@example.test',email_verified=True)
  with patch('cwic.chat_service_r161.owner',return_value=u),patch('cwic.access056.decisions',return_value={'paid_access':True}),patch('cwic.chat_service_r161.reserve') as reserve:
   with self.assertRaisesRegex(ValueError,'local academic recovery'):
    turn(u,{'action':'generate','question':'Review my academic recovery','excerpt':'private student evidence','consent':True,'mode':'explain'},lambda:True,lambda:True,request_id=str(uuid.uuid4()))
   reserve.assert_not_called()
