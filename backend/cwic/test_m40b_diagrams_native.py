"""Staged native HTTP contract; no model/provider calls."""
from unittest.mock import patch
from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APIRequestFactory,force_authenticate
from cwic.visual_api_r180 import visual
class DiagramNativeM40B(TestCase):
 def test_endpoint_authority_and_typed_canonical_response(self):
  user=get_user_model().objects.create_user('m40b@example.test',email_verified=True)
  factory=APIRequestFactory();url='/api/v1/auth/academic/assistant/visual/'
  drawing={'version':1,'title':'Force','description':'F acts to the right','width':100,'height':100,'objects':[{'kind':'arrow','color':'blue','x1':20,'y1':50,'x2':80,'y2':50}]}
  self.assertIn(visual(factory.post(url,drawing,format='json')).status_code,(401,403))
  def post(data):
   req=factory.post(url,data,format='json');force_authenticate(req,user=user);return visual(req)
  with patch('cwic.visual_api_r180.authenticated',return_value=True),patch('cwic.visual_api_r180.generation_owner',return_value=None):self.assertEqual(post(drawing).status_code,403)
  with patch('cwic.visual_api_r180.authenticated',return_value=True),patch('cwic.visual_api_r180.generation_owner',return_value=user):
   response=post(drawing);self.assertEqual(response.status_code,200);self.assertFalse(response.data['generated']);self.assertEqual(len(response.data['drawing']['objects']),3);self.assertEqual(response.data['drawing']['description'],drawing['description'])
   self.assertEqual(post(dict(drawing,objects=[dict(drawing['objects'][0],onload='bad')])).status_code,400)
