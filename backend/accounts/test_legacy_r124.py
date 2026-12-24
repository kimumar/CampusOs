from django.contrib.auth import get_user_model
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from .models import AcademicRecord

@override_settings(CWIC_CANDIDATE_ENABLED=True,CW_TRUST_ENABLED=False,CW_MANUAL_BACKUP_ONLY=False)
class LegacyConflictR124(TestCase):
    def test_exact_replay_and_atomic_conflict(self):
        user=get_user_model().objects.create_user(email='legacy124@example.test',email_verified=True)
        client=APIClient();client.force_authenticate(user)
        url='/api/v1/auth/academic-records/'
        def row(id,**extras):return {'kind':'lesson_note','id':id,'payload':{'id':id,'updated_at':timezone.now().isoformat(),'title':'Title','text':'Text',**extras}}
        a=row('a');post=lambda rows:client.post(url,{'records':rows},format='json',secure=True)
        self.assertEqual(post([a]).status_code,200);self.assertEqual(post([a]).status_code,200)
        self.assertEqual(post([row('b'),row('a',text='divergent')]).status_code,409)
        self.assertFalse(AcademicRecord.objects.filter(user=user,record_id='b').exists())
        self.assertEqual(AcademicRecord.objects.get(user=user,record_id='a').payload,a['payload'])
        self.assertEqual(post([row('a',deleted=True)]).status_code,409)
        deleted=row('t',deleted=True);self.assertEqual(post([deleted]).status_code,200);self.assertEqual(post([row('t')]).status_code,409)
