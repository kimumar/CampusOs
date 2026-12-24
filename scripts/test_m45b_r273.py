import unittest
from datetime import datetime,timezone
from accounts import brain_sync_rules_r105 as b
NOW=datetime(2026,12,14,tzinfo=timezone.utc)
SLOT='private_deletion_r273'
OWNER='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa'
A=b.deletion_id(OWNER,'lesson_note',{'id':'n1'})
B=b.deletion_id(OWNER,'recall_session',{'id':'r1'})
EPOCH='cccccccc-cccc-cccc-cccc-cccccccccccc'
class PrivateDeletionSync(unittest.TestCase):
    def test_monotone_union_and_clear_epoch(self):
        old=b.deletion_preserving_snapshot(OWNER,SLOT,None,{'record_digests':[A],'clear_id':EPOCH},NOW)
        value=b.deletion_preserving_snapshot(OWNER,SLOT,old,{'record_digests':[B]},NOW)
        self.assertEqual(value,{'record_digests':sorted([A,B]),'clear_id':EPOCH})
        self.assertEqual(b.deletion_preserving_snapshot(OWNER,SLOT,value,{'record_digests':[]},NOW),value)
        self.assertEqual(b.snapshot_parts(SLOT,value,NOW),(value,[]))
        self.assertEqual(b.decision(2,value,1,b.digest(old),old),'conflict')
    def test_divergent_epoch_and_malformed_input(self):
        old={'record_digests':[A],'clear_id':EPOCH}
        with self.assertRaises(ValueError):b.deletion_preserving_snapshot(OWNER,SLOT,old,{'record_digests':[B],'clear_id':'dddddddd-dddd-dddd-dddd-dddddddddddd'},NOW)
        for value in ({'record_digests':['private note']},{'record_digests':[A,A]},{'record_digests':[],'text':'private'},{'record_digests':[],'clear_id':None},{'record_digests':[f'{i:064x}' for i in range(901)]}):
            with self.assertRaises(ValueError):b.validate(SLOT,value,NOW)
    def test_no_private_payload_and_scope(self):
        self.assertNotEqual(A,b.deletion_id('another','lesson_note',{'id':'n1'}))
        with self.assertRaises(ValueError):b.validate_deletion_witnesses(SLOT,[A])
        self.assertEqual(b.validate(SLOT,{'record_digests':[A]},NOW),{'record_digests':[A]})
