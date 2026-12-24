"""Native API fixtures; must run on migrated Django/PostgreSQL before acceptance."""
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIRequestFactory,force_authenticate
from unittest.mock import patch
from .models import StudentUser,AcademicRecord
from .academic_sync_r98 import metadata_sync

@override_settings(CW_MANUAL_BACKUP_ONLY=False)
class MetadataHistoryR117(TestCase):
    def setUp(self):
        self.a=StudentUser.objects.create_user('m8-a@example.test',email_verified=True)
        self.b=StudentUser.objects.create_user('m8-b@example.test',email_verified=True)
        at=timezone.now().isoformat()
        self.payload={'id':'c','code':'M1','title':'Mechanics','units':3,'created_at':at,'updated_at':at,'is_deleted':False}
    def call(self,user,action,**data):
        request=APIRequestFactory().post('/academic/metadata-sync/',{'action':action,'metadata_version':3,'consent':True,**data},format='json')
        force_authenticate(request,user=user)
        with patch('cwic.access056.allowed',return_value=True):return metadata_sync(request)
    def push(self,expected=0,digest=None,deleted=False):
        return self.call(self.a,'push',changes=[{'kind':'course','id':'c','expected_revision':expected,'expected_digest':digest,'deleted':deleted,'payload':{**self.payload,'is_deleted':deleted}}]).data['results'][0]
    def test_cursor_rejects_restored_same_revision_and_other_account(self):
        r=self.push();self.assertEqual(r['state'],'accepted')
        c=self.call(self.a,'pull').data['cursor']
        self.assertEqual(self.call(self.b,'pull',cursor=c).status_code,409)
        AcademicRecord.objects.filter(user=self.a,record_id='c').update(payload={**self.payload,'title':'Restored alternate'})
        self.assertEqual(self.call(self.a,'pull',cursor=c).status_code,409)
    def test_newer_tombstone_and_replay(self):
        r=self.push();c=self.call(self.a,'pull').data['cursor']
        t=self.push(r['revision'],r['digest'],True)
        self.assertEqual(t['state'],'accepted')
        p=self.call(self.a,'pull',cursor=c);self.assertEqual(p.status_code,200)
        self.assertTrue(p.data['records'][0]['deleted'])
        self.assertEqual(self.push(t['revision'],t['digest'])['state'],'conflict')
    def test_older_server_revision_is_not_accepted(self):
        r=self.push();self.assertEqual(self.push(r['revision']+1,r['digest'])['state'],'conflict')
    def test_all_acknowledged_witnesses(self):
        r=self.push();w=[r['kind'],r['id'],r['revision'],r['digest'],r['deleted']]
        self.assertEqual(self.call(self.a,'verify',witnesses=[w]).data['verified'],1)
        self.assertEqual(self.call(self.b,'verify',witnesses=[w]).status_code,409)
        AcademicRecord.objects.filter(user=self.a,record_id='c').update(payload={**self.payload,'title':'Different restored data'})
        self.assertEqual(self.call(self.a,'verify',witnesses=[w]).status_code,409)
