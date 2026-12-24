import unittest
from campus_gigs.discovery.workable_approved034 import endpoint,normalize,collect_approved
class WorkableTests(unittest.TestCase):
    def test_reject_unsafe(self):
        for s in ('../x','', 'x', 'https://evil.com', 'x?q=1'):
            with self.assertRaises(ValueError):endpoint(s)
    def test_only_official_link(self):
        j={'id':'id123','title':'Junior Tutor','url':'https://apply.workable.com/j/123','state':'published'}
        src={'name':'Source','employer':'Employer'}
        result=normalize(src,{'jobs':[j,dict(j,url='https://evil.example/jobs/1')]})
        self.assertEqual(len(result),1)
        self.assertTrue(result[0]['review_required'])
    def test_excluded_closed(self):
        j={'id':'id123','title':'Tester','url':'https://apply.workable.com/j/123','state':'closed'}
        self.assertEqual(normalize({'name':'Src','employer':'Employer'},{'jobs':[j]}),[])
    def test_no_publish(self):
        s={'provider':'workable','approved_for_discovery':True,'name':'Employer','employer':'Employer','company':'employer'}
        r=collect_approved({'sources':[s]},fetcher=lambda c:{'jobs':[]})
        self.assertEqual(r['candidates'],[])
