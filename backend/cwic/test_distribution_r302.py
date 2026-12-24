"""Staged Django integration cases, no external provider calls."""
import json
from . import test_distribution_r301 as prior
from django.test import TestCase
from .academic_knowledge_r300 import canonical,digest
from .academic_knowledge_store_r300 import import_reviewed
from .academic_distribution_r301 import snapshot
from unittest.mock import patch
import os

class PartitionDistributionR302Tests(TestCase):
    setUp=prior.DistributionR301Tests.setUp
    def test_large_reviewed_snapshot(self):
        original=json.loads(self.raw)['records'][0]
        raw=canonical({'schema':1,'records':[{**original,'id':f't{i}','topic':f'Topic {i}','summary':'x'*1800} for i in range(75)]})
        grant={**self.g,'sha256':digest(raw),'source_sha256':digest(raw)}
        with patch.dict(os.environ,{'CW_REVIEWED_ACADEMIC_PACKS_R300':json.dumps([grant])}):
            import_reviewed(0,raw);bundle=snapshot();p=json.loads(bundle['payload']);self.assertEqual(p['schema'],2);self.assertEqual(sum(len(x['records']) for x in p['partitions']),75)
        # When review changes, the old large payload cannot be returned as current.
        self.assertEqual(json.loads(snapshot()['payload'])['records'],[])
