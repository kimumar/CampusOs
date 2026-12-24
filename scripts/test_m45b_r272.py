import unittest
from datetime import datetime, timezone
from accounts import brain_sync_rules_r105 as b
NOW=datetime(2026,12,14,tzinfo=timezone.utc)
OWNER='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa'
SLOT='brain_links'
A={'from':'café 🧪','to':'vectors','confirmed':True}
B={'from':'vectors','to':'mechanics','confirmed':True}
class PortableWitness(unittest.TestCase):
    def test_absent_row_and_surviving_record(self):
        d=b.deletion_id(OWNER,SLOT,A)
        v=b.deletion_preserving_snapshot(OWNER,SLOT,None,{'links':[B]},NOW,[d])
        self.assertEqual(v,{'links':[B],'_deleted_identity_digests':[d]})
        self.assertEqual(b.deletion_preserving_snapshot(OWNER,SLOT,v,{'links':[B]},NOW),v)
        with self.assertRaises(ValueError):b.deletion_preserving_snapshot(OWNER,SLOT,v,{'links':[A,B]},NOW)
    def test_reject_supplied_live_identity(self):
        with self.assertRaises(ValueError):b.deletion_preserving_snapshot(OWNER,SLOT,None,{'links':[A]},NOW,[b.deletion_id(OWNER,SLOT,A)])
    def test_owner_scope(self):
        self.assertNotEqual(b.deletion_id(OWNER,SLOT,A),b.deletion_id('another',SLOT,A))
        self.assertEqual(b.deletion_preserving_snapshot('another',SLOT,None,{'links':[A]},NOW,[b.deletion_id(OWNER,SLOT,A)])['links'],[A])
    def test_invalid_shapes(self):
        for x in [None,{},['x'],['A'*64],['0'*64]*2,[f'{i:064x}' for i in range(1025)]]:
            with self.assertRaises(ValueError):b.validate_deletion_witnesses(SLOT,x)
        with self.assertRaises(ValueError):b.validate_deletion_witnesses('coach_settings',['0'*64])
    def test_monotonic_union(self):
        d=b.deletion_id(OWNER,SLOT,A);e=b.deletion_id(OWNER,SLOT,B)
        old=b.deletion_preserving_snapshot(OWNER,SLOT,None,{'links':[B]},NOW,[d])
        v=b.deletion_preserving_snapshot(OWNER,SLOT,old,{'links':[]},NOW)
        self.assertEqual(v['_deleted_identity_digests'],sorted([d,e]))
        self.assertEqual(b.decision(4,old,4,b.digest(old),v),'write')
        self.assertEqual(b.decision(5,v,4,b.digest(old),old),'conflict')
