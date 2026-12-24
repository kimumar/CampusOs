"""Portable regression of backlog policies; native DB fixtures separate."""
import sys,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'backend'))
from campus_gigs.backlog_rules_r81 import explicit_remote_location, explicit_nigeria_scope, restriction_text, source_selection_cap, unchanged_retry_due, definite_closed_error
from campus_gigs.semantics047 import assess
from campus_gigs.expansion043 import enrich_from_page
from cwic.opportunity_semantics056 import eligibility
class R81(unittest.TestCase):
 def test_location(self):
    for s in ['Remote - Worldwide','Worldwide Remote','Remote: Africa','Nigeria - Remote']:self.assertTrue(explicit_remote_location(s))
    for s in ['Remote - US','Remote - Africa except Nigeria','Global company','Worldwide customers']:self.assertFalse(explicit_remote_location(s))
 def test_restriction(self):
    text='Applicants must be based in Nigeria.';self.assertTrue(explicit_nigeria_scope(text));self.assertFalse(assess({'title':'Junior clerk'},text)['restricted'])
    self.assertTrue(assess({'title':'Junior clerk'},text+' Must reside in the UK.')['restricted'])
    self.assertFalse(explicit_nigeria_scope('Applicants must be based in Nigeria or the US.'))
 def test_beginner(self):
    row={'title':'Support specialist'};self.assertEqual(assess(row,'Required experience: none')['beginner'],'supported');self.assertEqual(assess(row,'Required experience: none. Minimum five years of experience required.')['beginner'],'excluded')
 def test_structured(self):
    row={'title':'Support specialist','application_url':'https://example.com/jobs/a','_screening_description':''}
    for val,n in [('0',0),('24',24),('36',36)]:
        out=enrich_from_page(row,[{'title':row['title'],'experienceRequirements':{'monthsOfExperience':val}}]);self.assertEqual(out['_structured_experience_months'],n);self.assertEqual(assess(out,out['_screening_description'])['beginner'],'supported' if n<=24 else 'excluded')
 def test_retry(self):
    now=datetime.now(timezone.utc);self.assertEqual(unchanged_retry_due(1,now),now+timedelta(hours=6));self.assertEqual(unchanged_retry_due(10,now),now+timedelta(hours=72));self.assertEqual(source_selection_cap(50),100);self.assertEqual(source_selection_cap(12),24)
 def test_closed(self):
    for e in ['HTTP 404','HTTP 410']:self.assertTrue(definite_closed_error(ValueError(e)))
    for e in ['HTTP 403','HTTP 429','timeout']:self.assertFalse(definite_closed_error(ValueError(e)))
 def test_eligibility_headings(self):
    self.assertTrue(eligibility(['Who can apply?','Nigerian students']))
    self.assertTrue(eligibility(['Eligible countries','Nigeria']))
    self.assertTrue(eligibility(['Eligibility','All nationalities']))
    self.assertFalse(eligibility(['Eligibility','US citizens only']))
    self.assertFalse(eligibility(['Who can apply?','Nigerian students','Nigerian applicants are not eligible']))
    self.assertFalse(eligibility(['About us','Nigerian students']))
 def test_wiring(self):
    read=lambda p:(ROOT/p).read_text();r=read('backend/campus_gigs/recovery044.py');self.assertIn('hold_observations_r81',r);self.assertIn('source_selection_cap(budget)',r);self.assertIn('urgent=[c',r);self.assertIn('except WorkerStop',r)
    e=read('backend/campus_gigs/engine036.py');self.assertIn('definite_closed_error(exc)',e);self.assertIn('explicit_nigeria_scope(desc)',e);self.assertIn('closed_ids.intersection_update(recovery_ids)',e);self.assertIn('historical_provider_closed_r81',e)
    o=read('backend/cwic/opportunity_service054.py');self.assertIn("content_sha256='',failures=0",o);self.assertIn('opportunity__published=True',o);self.assertIn('source_current(current.source,a.opportunity.source_url)',o)
if __name__=='__main__':unittest.main()
