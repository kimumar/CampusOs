"""Offline tests (no external connections and no Django database)."""
import unittest
from campus_gigs.discovery.smartrecruiters_approved034 import endpoint, normalize, collect_approved

class SmartRecruitersTests(unittest.TestCase):
    def test_safe_endpoint(self):
        self.assertIn("company_1", endpoint("company_1"))
        for slug in ("../evil", "https://evil.com", "a", "a?q=x"):
            with self.assertRaises(ValueError): endpoint(slug)
    def test_review_only_and_official_url(self):
        row={"id":"12345678","name":"Junior Customer Support",
             "postingUrl":"https://jobs.smartrecruiters.com/Example/1234", "remote":True,
             "location":{"country":"Nigeria"}}
        source={"name":"Example board","employer":"Example"}
        result=normalize(source,{"content":[row,dict(row,id="evil-id",postingUrl="https://evil.invalid/a")]})
        self.assertEqual(len(result),1)
        self.assertTrue(result[0]["review_required"])
        self.assertFalse(result[0]["nigeria_eligible"])
    def test_no_config_no_fetch(self):
        r=collect_approved({"sources":[]},fetcher=lambda *args: (_ for _ in ()).throw(Exception("unexpected")))
        self.assertEqual(r["candidates"],[])
    def test_pagination_and_deduplication(self):
        item={"id":"12345678","name":"Research Assistant", "postingUrl":"https://jobs.smartrecruiters.com/Example/1234"}
        s={"provider":"smartrecruiters","approved_for_discovery":True,"company":"Example", "name":"Example","employer":"Example"}
        r=collect_approved({"sources":[s]},fetcher=lambda c,offset:{"content":[item,item]})
        self.assertEqual(len(r["candidates"]),1)
