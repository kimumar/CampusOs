"""Portable synchronization rule regressions, not ORM or Flutter acceptance."""
import unittest
from datetime import datetime,timezone
from pathlib import Path
from accounts.academic_sync_rules_r98 import decision,payload_digest,cursor_witness,witness_matches,metadata
from accounts.brain_sync_rules_r105 import decision as brain_decision,digest
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,tzinfo=timezone.utc).isoformat()
LIVE={'id':'a','created_at':NOW,'updated_at':NOW,'is_deleted':False,'code':'M1','title':'Mechanics','units':3}
DELETED=metadata('course','a',LIVE,True)
def row(revision=10,payload=LIVE,kind='course',rid='a'):
    return {'kind':kind,'id':rid,'revision':revision,'digest':payload_digest(payload),'deleted':payload['is_deleted'],'payload':payload}
class M8Rules(unittest.TestCase):
    def test_same_content_cannot_ack_rollback(self):
        self.assertEqual(decision(4,False,LIVE,5,payload_digest(LIVE),False,LIVE),'conflict')
    def test_same_revision_wrong_digest_cannot_ack(self):
        self.assertEqual(decision(4,False,LIVE,4,'0'*64,False,LIVE),'conflict')
    def test_old_retry_still_idempotent(self):
        self.assertEqual(decision(4,False,LIVE,0,None,False,LIVE),'accepted')
    def test_missing_server_row_conflicts(self):
        self.assertEqual(decision(0,False,None,4,payload_digest(LIVE),False,LIVE),'conflict')
    def test_witness_excludes_payload(self):
        self.assertEqual(cursor_witness(row()),['course','a',10,payload_digest(LIVE),False])
        self.assertNotIn('Mechanics',str(cursor_witness(row())))
    def test_witness_detects_missing_regressed_changed_and_wrong_identity(self):
        w=cursor_witness(row())
        for changed in (None,row(9),row(10,{**LIVE,'title':'Different'}),row(10,rid='b'),{'review_required':True}):
            self.assertFalse(witness_matches(w,changed))
        self.assertTrue(witness_matches(w,row()))
    def test_witness_accepts_newer_edit_and_deletion(self):
        w=cursor_witness(row())
        self.assertTrue(witness_matches(w,row(11,{**LIVE,'title':'Different'})))
        self.assertTrue(witness_matches(w,row(11,DELETED)))
    def test_witness_never_accepts_resurrection(self):
        self.assertFalse(witness_matches(cursor_witness(row(10,DELETED)),row(11)))
    def test_brain_replay_and_rollback(self):
        v={'links':[]}
        self.assertEqual(brain_decision(2,v,3,digest(v),v),'conflict')
        self.assertEqual(brain_decision(2,v,2,'0'*64,v),'conflict')
        self.assertEqual(brain_decision(2,v,0,None,v),'accepted')
    def test_client_and_server_wire_v3_and_markers(self):
        api=(ROOT/'mobile/lib/services/auth_api.dart').read_text()
        client=(ROOT/'mobile/lib/services/academic_metadata_sync_r98.dart').read_text()
        server=(ROOT/'backend/accounts/academic_sync_r98.py').read_text()
        self.assertIn("'metadata_version':3",api);self.assertIn('cursor_v3',client)
        self.assertIn('await apply(k,id,null,row)',client);self.assertIn('before??raw',client)
        self.assertIn('witness_matches(witness,snapshot(anchor)',server)
        self.assertIn("(1,2,3)",server)
        for name in ('course','lecture','academic_task'):
            self.assertIn('cannot be restored under the same ID',(ROOT/f'mobile/lib/services/{name}_storage.dart').read_text())
