from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import AcademicRecord
@override_settings(CWIC_CANDIDATE_ENABLED=True,CW_TRUST_ENABLED=False,CW_MANUAL_BACKUP_ONLY=False)
class LegacyDocumentPrivacyR215(TestCase):
 def test_document_derivatives_rejected_before_any_write_and_old_note_recovery_retained(self):
  owner=get_user_model().objects.create_user(email='privacy215@example.test',email_verified=True)
  client=APIClient();client.force_authenticate(owner);url='/api/v1/auth/academic-records/'
  def row(id,**extra):return {'kind':'lesson_note','id':id,'payload':{'id':id,'updated_at':timezone.now().isoformat(),'title':'Note','text':'Synthetic note',**extra}}
  good=row('n');bad=row('d',prepared_hash='private',index={'chunks':[],'text_hash':1})
  self.assertEqual(client.post(url,{'records':[good,bad]},format='json',secure=True).status_code,400)
  self.assertFalse(AcademicRecord.objects.filter(user=owner).exists())
  self.assertEqual(client.post(url,{'records':[good]},format='json',secure=True).status_code,200)
  res=client.post(url,{'records':[],'recovery_version':1},format='json',secure=True);self.assertEqual(res.status_code,200);self.assertEqual(res.data['records'][0]['payload'],good['payload'])
  other=get_user_model().objects.create_user(email='privacy215-other@example.test',email_verified=True);client.force_authenticate(other)
  res=client.post(url,{'records':[],'recovery_version':1},format='json',secure=True);self.assertEqual(res.data['records'],[])
