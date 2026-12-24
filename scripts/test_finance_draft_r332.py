"""Actual read-only orchestration, synthetic repository only."""
import json,unittest
from types import SimpleNamespace as NS
from scripts import test_financial_core_m54a_r329 as fixture
START,END,ALLOC=fixture.START,fixture.END,fixture.ALLOC
class DraftEvidence(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture.ReviewService();self.fixture.setUp();self.f=self.fixture
        self.inv=self.f.fn(self.f.actor,START,END)
    def submit(self,raw):
        return self.f.fn(self.f.actor,START,END,allocation_json=raw,methodology_sha256='a'*64,expected_inventory=self.inv['inventory_sha256'])
    def test_duplicate_key_refused_even_if_last_value_valid(self):
        raw=json.dumps(ALLOC).replace('"line_id": 1','"line_id": 999, "line_id": 1',1)
        with self.assertRaisesRegex(ValueError,'Duplicate allocation field'):self.submit(raw)
    def test_registry_change_invalidates_draft(self):
        self.f.env['University']=NS(objects=NS(order_by=lambda *a:NS(values_list=lambda *b:[(1,'Changed'),(2,'B')])))
        with self.assertRaisesRegex(ValueError,'Journal inventory changed'):self.submit(json.dumps(ALLOC))
    def test_same_review_version_across_json_whitespace(self):
        a=self.submit(json.dumps(ALLOC));b=self.submit(json.dumps(ALLOC,indent=4))
        self.assertEqual(a['allocation_version_sha256'],b['allocation_version_sha256']);self.assertFalse(a['payout_authorized'])
