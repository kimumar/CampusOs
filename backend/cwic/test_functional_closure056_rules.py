import unittest
from campus_gigs.duplicate_rules055l import review_groups, possible_identity
from .discovery053 import parse_feed, category

class FunctionalClosure056Rules(unittest.TestCase):
    def row(self,pk,source=1,url='https://example.test/job/1',**kwargs):
        return dict(pk=pk,source_id=source,application_url=url,employer='Example Inc',title='Junior Analyst',arrangement='remote',state='',city='')|kwargs
    def test_different_provider_links_propose_without_exact_match(self):
        result=review_groups([self.row(1),self.row(2,2,'https://another.test/jobs/9')])
        self.assertEqual(result['groups'],0)
        self.assertEqual(result['possible_review'][0]['job_ids'],[1,2])
    def test_exact_tracking_match_and_same_provider_exclusion(self):
        a=self.row(1);b=self.row(2,2,'https://example.test/job/1?utm_source=test')
        self.assertEqual(review_groups([a,b])['groups'],1)
        self.assertEqual(review_groups([a,b])['possible_groups'],0)
        self.assertEqual(review_groups([a,self.row(3,url='https://example.test/job/2')])['possible_groups'],0)
    def test_local_geography_and_seniority_preserved(self):
        a=self.row(1,arrangement='onsite',state='Lagos',city='Ikeja')
        b=self.row(2,2,'https://another.test/jobs/9',arrangement='onsite',state='Lagos',city='Lekki')
        self.assertEqual(review_groups([a,b])['possible_groups'],0)
        self.assertIsNone(possible_identity(a|{'city':''}))
        self.assertEqual(review_groups([self.row(1),self.row(2,2,'https://another.test/jobs/9',title='Senior Analyst')])['possible_groups'],0)
    def test_review_bounds(self):
        self.assertRaises(ValueError,review_groups,[],0)
        rows=[self.row(i,1+i%2,'https://example.test/job/'+str(i)) for i in range(101)]
        group=review_groups(rows)['possible_review'][0]
        self.assertEqual(group['members'],101);self.assertEqual(len(group['job_ids']),100)
    def test_invalid_duplicate_does_not_mask_valid_feed_entry(self):
        feed=b'<rss><channel><item><title>News</title><link>https://example.test/award/1</link></item><item><title>Tuition remission</title><link>https://example.test/award/1</link><description>Applications invited</description></item></channel></rss>'
        rows=parse_feed(feed,{'example.test'})
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['category'],'scholarship')
        feed=feed.replace(b'News',b'Scholarship')
        self.assertEqual(len(parse_feed(feed,{'example.test'})),1)
    def test_new_discovery_signals_not_publication(self):
        for title,expected in [('Tuition remission 2027','scholarship'),('Undergraduate research experience','research'),('Career readiness programme','academic_development')]:self.assertEqual(category(title),expected)
