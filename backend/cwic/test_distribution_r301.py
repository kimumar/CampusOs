"""Staged ORM tests: no external provider calls or model inference."""
import json,os
from unittest.mock import patch
from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from .academic_knowledge_r300 import canonical,digest
from .academic_knowledge_store_r300 import import_reviewed
from .academic_distribution_r301 import snapshot

class DistributionR301Tests(TestCase):
    def setUp(self):
        now=timezone.now(); reviewed=(now-timedelta(hours=1)).isoformat();self.raw=canonical({'schema':1,'records':[dict(id='synthetic',topic='Synthetic',discipline='Science',summary='Synthetic test material.',revision='1',published_at=reviewed,attribution='Synthetic test reviewer')]});self.g=dict(slot=0,approved=True,scope='public_academic',provider='wikipedia',license='CC-BY-SA-4.0',source_url='https://en.wikipedia.org/wiki/Synthetic',license_evidence_url='https://en.wikipedia.org/wiki/Synthetic',reviewed_at=reviewed,expires_at=(now+timedelta(days=1)).isoformat(),format='reviewed_pack',identifier='Synthetic',discipline='Science',attribution='Synthetic test reviewer',sha256=digest(self.raw),source_sha256=digest(self.raw));self.env=patch.dict(os.environ,{'CW_REVIEWED_ACADEMIC_PACKS_R300':json.dumps([self.g]),'CW_REVIEWED_ACADEMIC_FETCH_R300':''});self.env.start();self.addCleanup(self.env.stop)
    def test_import_projection_and_revocation(self):
        import_reviewed(0,self.raw);b=snapshot();self.assertEqual(len(json.loads(b['payload'])['records']),1)
        with patch.dict(os.environ,{'CW_REVIEWED_ACADEMIC_PACKS_R300':''}):self.assertEqual(json.loads(snapshot()['payload'])['records'],[])
    def test_missing_second_grant_withholds_set(self):
        import_reviewed(0,self.raw)
        with patch.dict(os.environ,{'CW_REVIEWED_ACADEMIC_PACKS_R300':json.dumps([self.g,{**self.g,'slot':1}])}):self.assertEqual(json.loads(snapshot()['payload'])['records'],[])
