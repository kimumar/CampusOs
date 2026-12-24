from django.test import SimpleTestCase
from campus_gigs.discovery_remoteok import normalize, collect
from campus_gigs.auto_rules import evaluate

def base():
    return {'id':'321','position':'Entry level Research Assistant','company':'Test Employer',
        'location':'Worldwide','url':'https://remoteok.com/remote-jobs/321',
        'description':'Remote position open to worldwide candidates, 0-2 years experience.'}
class RemoteOKFeedTests(SimpleTestCase):
    def test_worldwide_candidate(self):
        item=normalize(base());self.assertIsNotNone(item)
        self.assertEqual(evaluate(item,reuse_permitted=True)[0],'eligible')
    def test_unknown_geo_held_out(self):
        job=base();job['location']='';self.assertIsNone(normalize(job))
    def test_philippines_only_rejected(self):
        job=base();job['description']='Job opening exclusively for Filipino locals!';self.assertIsNone(normalize(job))
    def test_more_than_two_years_rejected(self):
        job=base();job['description']='Requires 3+ years of professional experience';item=normalize(job)
        self.assertEqual(evaluate(item,reuse_permitted=True)[0],'reject')
    def test_metadata_first_item_ignored(self):
        response=[{'legal':'terms'},base()]
        result=collect(lambda:response)
        self.assertEqual(len(result['candidates']),1)
    def test_no_hidden_source_error(self):
        result=collect(lambda:(_ for _ in ()).throw(OSError('offline')))
        self.assertEqual(len(result['errors']),1)
