"""Staged Django streaming response checks; no live model or provider."""
import json
from django.test import SimpleTestCase,RequestFactory
from django.http import JsonResponse
from cwic.chat_delivery_m43b import delivery,VERSION

class ChatDeliveryNativeM43B(SimpleTestCase):
 def test_private_stream_and_legacy_json(self):
  factory=RequestFactory();result={'answer':'Example α','generated':False,'premium':False,'usage':{'remaining':5}}
  response=delivery(factory.post('/chat',HTTP_X_CW_CHAT_DELIVERY=VERSION),result,lambda:True,JsonResponse)
  self.assertTrue(response.streaming);self.assertEqual(response['Cache-Control'],'private, no-store')
  rows=[json.loads(row) for row in response.streaming_content]
  self.assertEqual(rows[0]['text'],result['answer']);self.assertEqual(rows[-1]['result']['usage'],result['usage'])
  old=delivery(factory.post('/chat'),result,lambda:True,JsonResponse)
  self.assertFalse(old.streaming);self.assertEqual(json.loads(old.content),result)
 def test_revoked_and_reuse_receipt(self):
  req=RequestFactory().post('/chat',HTTP_X_CW_CHAT_DELIVERY=VERSION)
  with self.assertRaises(PermissionError):delivery(req,{'answer':'x','generated':False},lambda:False,JsonResponse)
  self.assertFalse(delivery(req,{'reuse_approved':True},lambda:True,JsonResponse).streaming)
 def test_android_endpoint_negotiates_once_through_existing_turn(self):
  from unittest.mock import patch
  from rest_framework.test import APIRequestFactory,force_authenticate
  from django.contrib.auth import get_user_model
  from cwic.chat_api_r161 import chat
  import uuid
  user=get_user_model()(pk=uuid.uuid4(),email='stream@example.test',email_verified=True)
  request=APIRequestFactory().post('/chat',{'action':'ask','question':'Explain energy','previous':None},format='json',HTTP_X_CW_CHAT_DELIVERY=VERSION,HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
  force_authenticate(request,user=user)
  with patch('cwic.chat_api_r161.authenticated',return_value=True),patch('cwic.chat_api_r161.delivery_authorizer',side_effect=lambda u,a:a),patch('cwic.chat_api_r161.turn',return_value={'answer':'Test answer','generated':False}) as turn:
   response=chat(request)
   self.assertTrue(response.streaming);self.assertEqual(turn.call_count,1)
   self.assertEqual(json.loads(list(response.streaming_content)[0])['text'],'Test answer')
