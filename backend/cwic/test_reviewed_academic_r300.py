"""Staged Django ORM tests. No provider traffic or production configuration."""
import json,os
from datetime import timedelta
from unittest.mock import patch,Mock
from django.test import TestCase
from django.utils import timezone
from .academic_knowledge_r300 import canonical,digest,slot_key,STATUS
from .academic_knowledge_store_r300 import import_reviewed,lookup,fetch_reviewed
from .models import KnowledgeSnapshot056

class ReviewedAcademicTests(TestCase):
    def setUp(self):
        now=timezone.now(); self.g=dict(slot=0,approved=True,scope='public_academic',provider='wikipedia',license='CC-BY-SA-4.0',source_url='https://en.wikipedia.org/wiki/Synthetic',license_evidence_url='https://en.wikipedia.org/wiki/Synthetic',reviewed_at=(now-timedelta(hours=1)).isoformat(),expires_at=(now+timedelta(days=1)).isoformat(),format='reviewed_pack',identifier='Synthetic',discipline='Science',attribution='Synthetic test reviewer')
        self.raw=self.make('Synthetic text.')
        self.env=patch.dict(os.environ,{'CW_REVIEWED_ACADEMIC_PACKS_R300':json.dumps([self.g]),'CW_REVIEWED_ACADEMIC_FETCH_R300':''});self.env.start();self.addCleanup(self.env.stop)
    def make(self,summary):
        raw=canonical({'schema':1,'records':[dict(id='sample',topic='Synthetic',discipline=self.g['discipline'],summary=summary,revision='1',published_at=self.g['reviewed_at'],attribution=self.g['attribution'])]});self.g.update(sha256=digest(raw),source_sha256=digest(raw));return raw
    def test_import_read_and_replace(self):
        import_reviewed(0,self.raw);self.assertIn('Synthetic text.',lookup('Synthetic'))
        newer=self.make('Revised text.')
        with patch.dict(os.environ,{'CW_REVIEWED_ACADEMIC_PACKS_R300':json.dumps([self.g])}):
            self.assertIsNone(lookup('Synthetic'));import_reviewed(0,newer);self.assertIn('Revised text.',lookup('Synthetic'))
        self.assertEqual(KnowledgeSnapshot056.objects.filter(status=STATUS).count(),1)
    def test_revoked_and_corrupt(self):
        import_reviewed(0,self.raw)
        with patch.dict(os.environ,{'CW_REVIEWED_ACADEMIC_PACKS_R300':''}):self.assertIsNone(lookup('Synthetic'))
        KnowledgeSnapshot056.objects.filter(pk=slot_key(0)).update(rows=[{'pack':'{}'}]);self.assertIsNone(lookup('Synthetic'))
    def test_wrong_bytes_never_replace(self):
        import_reviewed(0,self.raw)
        with self.assertRaises(ValueError):import_reviewed(0,self.raw+b' ')
        self.assertIn('Synthetic text.',lookup('Synthetic'))
    def test_namespace_collision(self):
        KnowledgeSnapshot056.objects.create(feed_key=slot_key(0),grant='x',publisher='Other',checked_at=timezone.now(),status='ok',rows=[])
        with self.assertRaises(ValueError):import_reviewed(0,self.raw)
        self.assertEqual(KnowledgeSnapshot056.objects.get(pk=slot_key(0)).status,'ok')
    def test_fetch_disabled(self):
        transport=Mock()
        with self.assertRaises(ValueError):fetch_reviewed(0,transport=transport)
        transport.assert_not_called()
