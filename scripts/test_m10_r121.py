"""Actual server graph-rule tests and static mobile integration contracts."""
import unittest
from pathlib import Path
from datetime import datetime, timezone
from accounts.brain_sync_rules_r105 import validate, decision, digest
ROOT=Path(__file__).resolve().parents[1]
NOW=datetime(2026,12,10,tzinfo=timezone.utc)
def graph(*pairs):return {'links':[{'from':a,'to':b,'confirmed':True} for a,b in pairs]}
def read(name):return (ROOT/name).read_text()
class M10Rules(unittest.TestCase):
    def test_confirmed_graph_normalization_and_idempotent_retry(self):
        a=graph(('course-b::motion','course-b::forces'),('course-a::algebra','course-b::motion'))
        normalized=validate('brain_links',a,NOW)
        self.assertEqual(normalized,graph(('course-a::algebra','course-b::motion'),('course-b::motion','course-b::forces')))
        self.assertEqual(decision(5,normalized,4,'f'*64,normalized),'accepted')
        self.assertEqual(decision(5,normalized,4,'f'*64,graph()),'conflict')
        self.assertEqual(decision(5,normalized,5,digest(normalized),graph()),'write')
    def test_long_cycle_rejected_even_if_intermediate_topic_not_observed_locally(self):
        pairs=[(str(i),str(i+1)) for i in range(199)]+[('199','0')]
        with self.assertRaisesRegex(ValueError,'Cyclic'):validate('brain_links',graph(*pairs),NOW)
    def test_boundary_and_identity(self):
        pairs=[(str(i),str(i+1)) for i in range(200)]
        self.assertEqual(len(validate('brain_links',graph(*pairs),NOW)['links']),200)
        for invalid in [graph(*pairs,('200','201')),graph(('a',' a')),graph(('a','b ')),graph(('a','b\n')),graph(('a','data:x')),graph(('a','x'*241))]:
            with self.subTest(invalid=str(invalid)[:100]),self.assertRaises(ValueError):validate('brain_links',invalid,NOW)
    def test_private_fields_and_unconfirmed_rejected(self):
        for row in [{'from':'a','to':'b','confirmed':False},{'from':'a','to':'b','confirmed':True,'note':'private'}]:
            with self.assertRaises(ValueError):validate('brain_links',{'links':[row]},NOW)
    def test_oversize_unicode_payload_rejected(self):
        with self.assertRaisesRegex(ValueError,'too large'):validate('brain_links',graph(*[(str(i)+'é'*230,'z') for i in range(200)]),NOW)
class M10Wiring(unittest.TestCase):
    def test_discovery_not_persisted_or_external(self):
        s=read('mobile/lib/services/academic_topic_discovery_r121.dart')
        for x in ['http://','https://','AuthApi','Hive','dart:io','write(']:self.assertNotIn(x,s)
        for x in ['posting.length<25','best.length>12','similarity<0.5','order unknown','suggested order is unverified']:
            self.assertIn(x,s)
    def test_explicit_confirmation_and_all_graph_cycle_checks(self):
        s=read('mobile/lib/screens/academic_coach_m02.dart')
        self.assertIn('AcademicBrainR89.discoverTopics(topics',s);self.assertNotIn('topics.take(60)',s)
        self.assertIn("suggestedFrom:pair['from']?.toString()",s)
        self.assertLess(s.index("'Confirm a prerequisite'"),s.index("validatedLinks(allNodes,next)"))
        self.assertLess(s.index('syncSizeAllowed(next)'),s.index("replaceIfCurrent('brain_links',fresh"))
    def test_consumer_and_privacy_scope(self):
        for name in ['services/study_mission_storage.dart','screens/academic_report_screen.dart','screens/academic_coach_m02.dart','screens/academic_assistant_r90.dart']:
            self.assertIn('AcademicBrainR89.memory(',read('mobile/lib/'+name))
        s=read('mobile/lib/services/academic_brain_r89.dart');self.assertIn('deletedIds',s);self.assertIn('conflicts.contains(entry.key)',s);self.assertIn('weakSourceByCourse[id]',s)
        self.assertIn("p.get('consent') is not True",read('backend/accounts/brain_sync_r105.py'))
