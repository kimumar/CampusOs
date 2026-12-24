"""Bounded official feed recovery tests; no network and no database required."""
import unittest
from urllib.parse import parse_qs, urlparse
from campus_gigs.discovery.collector import collect, fetch_json

GH = {'name':'GH employer','employer':'GH','provider':'greenhouse','board':'employer','approved_for_discovery':True}
LV = {'name':'Lever employer','employer':'LV','provider':'lever','board':'employer','approved_for_discovery':True}

class CollectorPagingTests(unittest.TestCase):
    def test_lever_pages_and_deduplicates(self):
        calls=[]
        def fetch(url):
            calls.append(url)
            q=parse_qs(urlparse(url).query)
            skip=int(q.get('skip',[0])[0]); limit=int(q.get('limit',[75])[0])
            return [dict(id=str(i), text='Research Intern', hostedUrl=f'https://jobs.lever.co/employer/{i}', location='Remote Nigeria',descriptionPlain='Undergraduate applications welcome') for i in range(skip,min(110,skip+limit))]
        results=collect({'sources':[LV]},fetcher=fetch)
        self.assertEqual(len(results['candidates']),110)
        self.assertEqual(results['errors'],[])
        self.assertGreaterEqual(len(calls),2)
        self.assertTrue(all(c['_screening_description'] for c in results['candidates']))
        self.assertTrue(all(c['description']=='' for c in results['candidates']))

    def test_lever_reduces_oversized_page(self):
        calls=[]
        def fetch(url):
            q=parse_qs(urlparse(url).query); limit=int(q['limit'][0]); calls.append(limit)
            if limit>30: raise ValueError('Response exceeds safety size limit')
            return []
        result=collect({'sources':[LV]},fetcher=fetch)
        self.assertFalse(result['errors'])
        self.assertLessEqual(calls[-1],30)

    def test_greenhouse_oversize_fallback_detail(self):
        calls=[]
        def fetch(url):
            calls.append(url)
            if 'content=true' in url: raise ValueError('Response exceeds safety size limit')
            if 'content=false' in url:
                return {'jobs':[{'id':10, 'title':'Writing Intern', 'absolute_url':'https://job-boards.greenhouse.io/employer/jobs/10','location':{'name':'Remote Nigeria'}}]}
            if url.endswith('/jobs/10'):
                return {'content':'<p>Undergraduate applicants welcome</p>'}
            raise ValueError('Unexpected endpoint')
        results=collect({'sources':[GH]},fetcher=fetch)
        self.assertEqual(len(results['candidates']),1)
        self.assertEqual(results['errors'],[])
        self.assertEqual(results['candidates'][0]['_screening_description'],'Undergraduate applicants welcome')
        self.assertIn('content=false', ' '.join(calls))

    def test_failed_board_reported_without_crashing_others(self):
        def fetch(url):
            if '/v1/boards/' in url: raise ValueError('Bad response')
            return []
        result=collect({'sources':[GH, LV]},fetcher=fetch)
        self.assertEqual(result['boards_checked'],2)
        self.assertEqual(len(result['errors']),1)

if __name__ == '__main__': unittest.main()

class GreenhouseWorkplaceTests(unittest.TestCase):
    def test_structured_workplace_type_propagated(self):
        from campus_gigs.discovery.collector import normalise
        src={'name':'Demo','provider':'greenhouse','employer':'Demo'}
        payload={'jobs':[{'id':1,'title':'Research Intern','absolute_url':'https://job-boards.greenhouse.io/demo/jobs/1','location':{'name':'Lagos Nigeria'},'metadata':[{'name':'Workplace Type','value':'Hybrid'}]}]}
        self.assertEqual(normalise(src,payload)[0]['workplace_type'],'hybrid')
