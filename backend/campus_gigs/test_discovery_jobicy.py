import unittest
from campus_gigs.discovery_jobicy import normalize,collect
from campus_gigs.auto_rules import evaluate
class JobicyTest(unittest.TestCase):
 def job(self,**changes):
  d=dict(id=10,url='https://jobicy.com/jobs/10',jobTitle='Research Assistant',companyName='Acme',jobGeo='Anywhere',jobLevel='Entry',jobDescription='Remote worldwide, 1 year of relevant experience.',salaryMin=None)
  d.update(changes);return d
 def test_anywhere(self):self.assertEqual(evaluate(normalize(self.job()),reuse_permitted=True)[0],'eligible')
 def test_philippines_block(self):self.assertIsNone(normalize(self.job(jobDescription='Only available to Filipino locals!')))
 def test_latam_block(self):self.assertIsNone(normalize(self.job(jobDescription='Location: Remote - Latin America and Caribbean.')))
 def test_europe_geo_block(self):self.assertIsNone(normalize(self.job(jobGeo='Europe')))
 def test_too_many_years(self):self.assertEqual(evaluate(normalize(self.job(jobDescription='Remote worldwide, requires 3+ years of professional experience.')),reuse_permitted=True)[0],'reject')
 def test_missing_pay(self):self.assertEqual(evaluate(normalize(self.job()),reuse_permitted=True)[2]['pay_status'],'unconfirmed')
 def test_metadata_no_description_saved(self):self.assertNotIn('experience',normalize(self.job())['title'])
 def test_cursor(self):
  calls=[]
  def f(url):
   calls.append(url)
   return {'jobs':[self.job()] if len(calls)==1 else [self.job(id=11)],'nextCursor':'abc' if len(calls)==1 else None,'hasMore':len(calls)==1}
  self.assertEqual(len(collect(fetcher=f)['candidates']),2)
  self.assertIn('cursor=abc',calls[-1])
 def test_live_exclusion_records(self):
  out=collect(fetcher=lambda url:{'jobs':[self.job(jobDescription='Job opening exclusive only to Filipino locals!')],'nextCursor':None,'hasMore':False})
  self.assertEqual(len(out['excluded']),1)
  self.assertEqual(len(out['candidates']),0)
if __name__=='__main__':unittest.main()
