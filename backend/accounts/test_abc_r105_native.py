"""Native fixtures staged for Django execution; not portable acceptance."""
from unittest.mock import patch
from django.test import TestCase,override_settings
from rest_framework.test import APIRequestFactory,force_authenticate
from accounts.models import StudentUser,AcademicRecord
from accounts.brain_sync_r105 import brain_sync
from accounts.brain_sync_rules_r105 import digest, deletion_id
from cwic.models import DomainEvent
from cwic.retention_inventory_m08 import inventory

@override_settings(CW_MANUAL_BACKUP_ONLY=False)
class BrainSnapshotNative(TestCase):
    def setUp(self):
        self.user=StudentUser.objects.create_user('brain-r105@example.test',email_verified=True)
        self.other=StudentUser.objects.create_user('other-r105@example.test',email_verified=True)
    def call(self,user,action,**kwargs):
        req=APIRequestFactory().post('/api/academic/brain-sync/',{'action':action,'slot':'brain_links','consent':True,**kwargs},format='json')
        force_authenticate(req,user=user)
        with patch('accounts.brain_sync_r105.allowed',return_value=True),patch('accounts.remote_enforcement_m11_r36.pending_required',return_value=False):
            return brain_sync(req)
    def test_account_cas_replay_conflict_and_clear(self):
        first={'links':[{'from':'a','to':'b','confirmed':True}]};empty={'links':[]}
        result=self.call(self.user,'push',value=first,expected_revision=0,expected_digest=None)
        self.assertEqual(result.status_code,200);self.assertEqual(result.data['state'],'accepted');rev=result.data['revision']
        self.assertEqual(self.call(self.user,'push',value=first,expected_revision=0,expected_digest=None).data['revision'],rev)
        self.assertEqual(self.call(self.other,'pull').data['revision'],0)
        self.assertEqual(self.call(self.user,'push',value=empty,expected_revision=0,expected_digest=None).data['state'],'conflict')
        clear=self.call(self.user,'push',value=empty,expected_revision=rev,expected_digest=digest(first))
        self.assertGreater(clear.data['revision'],rev);self.assertEqual(clear.data['value'],empty)
        self.assertEqual(AcademicRecord.objects.filter(user=self.user,kind='brain_state').count(),1)
        self.assertEqual(len(clear.data['deletion_witnesses']),1)
        self.assertEqual(self.call(self.user,'push',value=first,expected_revision=clear.data['revision'],expected_digest=clear.data['digest']).status_code,409)
        self.assertEqual(self.call(self.other,'push',value=first,expected_revision=0,expected_digest=None).status_code,200)
        self.assertEqual(self.call(self.user,'pull').data['value'],empty)
    def test_client_deletion_witness_without_prior_server_record(self):
        removed={'from':'private topic','to':'vectors','confirmed':True}
        survivor={'from':'vectors','to':'mechanics','confirmed':True}
        mark=deletion_id(self.user.pk,'brain_links',removed)
        initial=self.call(self.user,'push',value={'links':[survivor]},expected_revision=0,expected_digest=None,deletion_witnesses=[mark])
        self.assertEqual(initial.status_code,200)
        self.assertEqual(initial.data['deletion_witnesses'],[mark])
        self.assertEqual(self.call(self.user,'pull').data['value'],{'links':[survivor]})
        stale=self.call(self.user,'push',value={'links':[removed,survivor]},expected_revision=initial.data['revision'],expected_digest=initial.data['digest'])
        self.assertEqual(stale.status_code,409)
        self.assertEqual(self.call(self.other,'pull').data['revision'],0)
        self.assertEqual(self.call(self.other,'push',value={'links':[removed]},expected_revision=0,expected_digest=None).status_code,200)
    def test_private_deletion_slot_is_account_bound_and_monotonic(self):
        slot='private_deletion_r273'
        mark=deletion_id(self.user.pk,'lesson_note',{'id':'n1'})
        initial=self.call(self.user,'push',slot=slot,value={'record_digests':[mark]},expected_revision=0,expected_digest=None)
        self.assertEqual(initial.status_code,200)
        self.assertEqual(self.call(self.other,'pull',slot=slot).data['revision'],0)
        self.assertEqual(self.call(self.user,'pull',slot=slot).data['value'],{'record_digests':[mark]})
        merged=self.call(self.user,'push',slot=slot,value={'record_digests':[]},expected_revision=initial.data['revision'],expected_digest=initial.data['digest'])
        self.assertEqual(merged.status_code,200)
        self.assertEqual(merged.data['value'],{'record_digests':[mark]})
    def test_expected_owner_rejects_foreign_deletion_sync(self):
        response=self.call(self.user,'push',slot='private_deletion_r273',expected_owner=str(self.other.pk),value={'record_digests':['a'*64]},expected_revision=0,expected_digest=None)
        self.assertEqual(response.status_code,403)
        self.assertFalse(AcademicRecord.objects.filter(user=self.user,kind='brain_state',record_id='private_deletion_r273').exists())
    @override_settings(CW_MANUAL_BACKUP_ONLY=True)
    def test_manual_backup_only_blocks_write(self):
        self.assertEqual(self.call(self.user,'push',value={'links':[]},expected_revision=0,expected_digest=None).status_code,409)
    def test_retention_detects_nested_identity_without_disclosure(self):
        event=DomainEvent.objects.create(key='r105-fixture',kind='private.fixture',payload={'nested':{'recipient':str(self.user.pk),'secret':'unlinked-fixture-secret'}})
        report=inventory(self.user)
        self.assertTrue(any(r['field']=='unlinked_identity_reference' and r['classification']=='retention_or_shared_review' for r in report['relations']))
        self.assertNotIn('unlinked-fixture-secret',str(report));self.assertTrue(DomainEvent.objects.filter(pk=event.pk).exists())
