"""Staged database tests for reviewed-source completeness; no external calls."""
import json,os
from unittest.mock import patch
from django.test import TestCase
from .test_distribution_r301 import DistributionR301Tests as Prior
from .academic_knowledge_store_r300 import import_reviewed,lookup
class CompleteLookupR303Tests(TestCase):
    setUp=Prior.setUp
    def test_paid_lookup_withholds_incomplete_active_set(self):
        import_reviewed(0,self.raw)
        self.assertIn('Synthetic test material',lookup('Synthetic'))
        with patch.dict(os.environ,{'CW_REVIEWED_ACADEMIC_PACKS_R300':json.dumps([self.g,{**self.g,'slot':1}])}):
            self.assertIsNone(lookup('Synthetic'))
