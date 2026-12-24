import unittest
from .collector import board_endpoint, normalise, collect
class CollectorTests(unittest.TestCase):
    def test_endpoints_and_reject_invalid(self):
        self.assertIn("boards-api.greenhouse.io",board_endpoint({"provider":"greenhouse","board":"example"}))
        with self.assertRaises(ValueError): board_endpoint({"provider":"greenhouse","board":"https://evil"})
    def test_greenhouse_review_only(self):
        c=normalise({"provider":"greenhouse","name":"Firm","employer":"Firm"},{"jobs":[{"id":1,"title":"Intern","absolute_url":"https://example.org/1","location":{"name":"Lagos"},"content":"Paid"}]})
        self.assertEqual(len(c),1)
        self.assertFalse(c[0]["paid_confirmed"])
        self.assertTrue(c[0]["review_required"])
    def test_lever(self):
        c=normalise({"provider":"lever","name":"Firm","employer":"Firm"},[{"id":"a","text":"Analyst","hostedUrl":"https://example.org/2","descriptionPlain":"role"}])
        self.assertEqual(c[0]["title"],"Analyst")
    def test_no_source_no_jobs(self): self.assertEqual(collect({"sources":[]})["candidates"],[])
    def test_unapproved_source_is_not_polled(self):
        self.assertEqual(collect({"sources":[{"name":"x","provider":"lever","board":"example","approved_for_reuse":False}]},fetcher=lambda u: (_ for _ in ()).throw(AssertionError("fetch called")))["boards_checked"],0)
if __name__=="__main__": unittest.main()
