import unittest
from datetime import datetime, timezone
from .career_pipeline_m04 import prioritize_candidates,bounded_batch,catalogue_filters
from .career_rules056 import hub_candidates,directory_leads
from .discovery053 import category
from .opportunity_rules054 import assess
from campus_gigs.semantics047 import assess as job_assess

class CareerPipelineM04(unittest.TestCase):
    def rows(self,n):return [{'title':f'Student Scholarship {i}','source_url':f'https://example.test/awards/{i}'} for i in range(n)]
    def scope(self,url):return url.startswith('https://example.test/awards/')
    def test_busy_hub_no_first_page_starvation(self):
        rows=self.rows(250);known={r['source_url']:2 for r in rows[:100]}
        selected,stats=prioritize_candidates(rows,known,self.scope)
        self.assertEqual(selected,rows[100:200]);self.assertEqual(stats,{'scanned_distinct':250,'already_tracked':100,'deferred_candidates':50})
        known.update({r['source_url']:2 for r in selected})
        self.assertEqual(prioritize_candidates(rows,known,self.scope)[0],rows[200:])
    def test_canonical_tracking_dedup_preserves_identity(self):
        rows=self.rows(1);rows += [dict(rows[0],source_url=rows[0]['source_url']+'?utm_source=x'),dict(rows[0],source_url=rows[0]['source_url']+'?id=2')]
        out,_=prioritize_candidates(rows,{},self.scope)
        self.assertEqual(len(out),2);self.assertTrue(out[1]['source_url'].endswith('?id=2'))
    def test_scope_and_repair_priority(self):
        rows=self.rows(3)+[{'source_url':'https://unapproved.test/award'}]
        out,_=prioritize_candidates(rows,{rows[0]['source_url']:2,rows[1]['source_url']:1},self.scope)
        self.assertEqual(out,[rows[2],rows[1]])
    def test_bounded_parser_and_batch(self):
        raw=''.join(f'<a href="/awards/{i}">Student Scholarship {i}</a>' for i in range(150)).encode()
        self.assertEqual(len(hub_candidates(raw,'https://example.test/hub',{'example.test'})[0]),100)
        self.assertEqual(len(hub_candidates(raw,'https://example.test/hub',{'example.test'},limit=1000)[0]),150)
        self.assertEqual([bounded_batch(i) for i in (0,5,8,100)],[5,5,8,10])
        with self.assertRaises(ValueError):bounded_batch(-1)
        with self.assertRaises(ValueError):prioritize_candidates([],{},self.scope,101)
    def test_new_discovery_language_is_not_publication(self):
        title='Student Capacity Building Programme';self.assertEqual(category(title),'academic_development')
        self.assertEqual(category('Research Experience for Undergraduates'),'research')
        raw=f'<h1>{title}</h1><p>Apply by 15 February 2027</p><p>Students are welcome</p>'.encode()
        self.assertEqual(assess(raw,title,datetime(2026,12,6,tzinfo=timezone.utc))['status'],'review')
        self.assertEqual(directory_leads(b'<a href="/awards/calls">Open calls</a><a href="https://evil.test/awards/calls">Open calls</a>','https://example.test/hub',self.scope),[('https://example.test/awards/calls','hub')])
    def test_explicit_job_language_still_requires_other_gates(self):
        desc='No paid work experience required. All duties are carried out remotely. Applicants residing in any country are eligible.'
        r=job_assess({'title':'Support Assistant'},desc)
        self.assertEqual(r['beginner'],'supported');self.assertTrue(r['remote_signal']);self.assertTrue(r['global_signal'])
        self.assertEqual(job_assess({'title':'Senior Engineer'},desc)['beginner'],'excluded')
        self.assertTrue(job_assess({'title':'Support Assistant'},desc+' Must reside in Germany.')['restricted'])
    def test_filter_validation(self):
        self.assertEqual(catalogue_filters('  research   award  ','research'),('research award','research'))
        for q,c in [('x'*101,''),('','not-a-category')]:
            with self.assertRaises(ValueError):catalogue_filters(q,c)
