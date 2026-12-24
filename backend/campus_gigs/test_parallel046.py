from django.test import SimpleTestCase
from .parallel046 import batches,fetch_group
from .employers046 import directory,bottlenecks
class Parallel046Tests(SimpleTestCase):
    def test_group_distinct_hosts(self):
        groups=list(batches([('a',1),('a',2),('b',3),(None,4)],lambda x:x[0]));self.assertEqual(groups,[[('a',1),('b',3)],[('a',2)],[(None,4)]])
    def test_failure_isolated(self):
        def f(x):
            if x==2:raise ValueError('fail')
            return x
        r=fetch_group([1,2,3],f);self.assertEqual(r[0],(1,None));self.assertIsInstance(r[1][1],ValueError);self.assertEqual(r[2],(3,None))
    def test_directory_dedup(self):
        rows=[dict(method='greenhouse',url='https://boards.greenhouse.io/a',official='https://example.com/careers',approved=True,status='operational',qualified=2),dict(method='lever',url='https://jobs.lever.co/a',official='https://www.example.com/jobs',approved=True,status='connected',qualified=1)]
        self.assertEqual(directory(rows)['approved_employer_identities'],1)
    def test_bottleneck(self):
        self.assertIn('explore_new_employers',bottlenecks({'raw':100,'duplicate':40,'new_primary':2}))
