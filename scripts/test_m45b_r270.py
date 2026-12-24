import unittest
from datetime import datetime, timezone
from accounts import brain_sync_rules_r105 as b
NOW=datetime(2026,12,14,tzinfo=timezone.utc)
class Deletion(unittest.TestCase):
    def graph(self,*edges):return {'links':[{'from':a,'to':z,'confirmed':True} for a,z in edges]}
    def test_graph_deletion_and_fresh_cas(self):
        slot='brain_links';before=self.graph(('private-a','private-b'));empty=self.graph()
        snapshot=b.deletion_preserving_snapshot('owner',slot,before,empty,NOW)
        self.assertNotIn('private-a',str(snapshot))
        value,witnesses=b.snapshot_parts(slot,snapshot,NOW)
        self.assertEqual(value,empty);self.assertEqual(len(witnesses),1)
        self.assertEqual(b.deletion_preserving_snapshot('owner',slot,snapshot,empty,NOW),snapshot)
        self.assertEqual(b.decision(2,snapshot,1,b.digest(before),snapshot),'accepted')
        with self.assertRaises(ValueError):b.deletion_preserving_snapshot('owner',slot,snapshot,before,NOW)
        next=b.deletion_preserving_snapshot('owner',slot,snapshot,self.graph(('c','d')),NOW)
        self.assertEqual(next['_deleted_identity_digests'],witnesses)
        self.assertNotEqual(b.deletion_id('other',slot,before['links'][0]),witnesses[0])
    def test_trial_deletion(self):
        slot='brain_interventions_r90';row=dict(id='trial-a',course_id='c',minutes=25,created_at='2026-12-10T00:00:00+00:00',status='pending',baseline_minutes=50,baseline_days=2)
        before=b.validate(slot,{'entries':[row]},NOW);after=b.deletion_preserving_snapshot('owner',slot,before,{'entries':[]},NOW)
        self.assertNotIn('trial-a',str(after))
        with self.assertRaises(ValueError):b.deletion_preserving_snapshot('owner',slot,after,before,NOW)
    def test_malformed_and_noncanonical(self):
        for vals in [['abc'],['a'*64,'a'*64],['b'*64,'a'*64],['A'*64]]:
            with self.assertRaises(ValueError):b.snapshot_parts('brain_links',{'links':[],'_deleted_identity_digests':vals},NOW)
        with self.assertRaises(ValueError):b.snapshot_parts('brain_links',self.graph(('z','b'),('a','c')),NOW)
