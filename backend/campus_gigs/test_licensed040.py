import json
from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase,SimpleTestCase
from django.utils import timezone
from . import licensed040 as l
from .engine036 import screen, audit
from .models import JobSource,SourceEvidence037

def posting(**kw):
    return {'@type':'JobPosting','title':'Junior Assistant','description':'Paid role. No experience required. Applicants in Nigeria welcome.','hiringOrganization':{'name':'Example Employer'},'url':'https://jobs.lever.co/example/12345678-1234-1234-1234-123456789abc','jobLocationType':'TELECOMMUTE','applicantLocationRequirements':{'name':'Nigeria'},**kw}
def html(row):return ('<script type="application/ld+json">'+json.dumps(row)+'</script>').encode()
def payload(rows=()):return json.dumps({'x-rights':'Free to redistribute with attribution: "'+l.CREDIT+'"','jobs':list(rows)}).encode()
class LicensedParsing(SimpleTestCase):
    def test_rights_required(self):
        with self.assertRaises(l.PermissionMissing):l.parse_feed(b'{"jobs":[]}')
    def test_positive(self):
        row=l.normalize_record(posting());actual=l.primary_record(row,html(posting()));self.assertEqual(actual['location'],'Remote - Nigeria');self.assertEqual(screen(actual,{'provider':l.PROVIDER,'host':l.HOST},True)[0],'publish')
    def test_no_fake_salary(self):
        feed=posting(baseSalary={'@type':'MonetaryAmount','currency':'USD','value':{'@type':'QuantitativeValue','value':87321,'unitText':'YEAR'}})
        row=l.normalize_record(feed)
        actual=l.primary_record(row,html(posting(description='No experience required. Applicants in Nigeria welcome.')))
        self.assertIsNotNone(actual)
        decision,reason,meta,status=screen(actual,{'provider':l.PROVIDER,'host':l.HOST},True)
        self.assertEqual(decision,'publish');self.assertFalse(meta['paid_confirmed']);self.assertEqual(meta['pay'],'Compensation not disclosed')
        self.assertNotIn('87321',json.dumps(actual,default=str))
        unpaid=l.primary_record(row,html(posting(description='Explicitly unpaid role. No experience required. Applicants in Nigeria welcome.')))
        self.assertIsNotNone(unpaid)
        decision,reason,meta,status=screen(unpaid,{'provider':l.PROVIDER,'host':l.HOST},True)
        self.assertEqual(decision,'publish');self.assertFalse(meta['paid_confirmed']);self.assertEqual(meta['pay'],'Unpaid')
    def test_excluded(self):
        row=l.normalize_record(posting());actual=l.primary_record(row,html(posting(applicantLocationRequirements={'name':'United States'})));self.assertEqual(screen(actual,{'provider':l.PROVIDER,'host':l.HOST},True)[0],'reject')
    def test_generic(self):self.assertIsNone(l.normalize_record(posting(title='Graduate talent pool')))
    def test_no_other_hosts(self):self.assertIsNone(l.direct_url('https://evil.example/jobs/1'))
    def test_wrong_employer(self):self.assertIsNone(l.primary_record(l.normalize_record(posting()),html(posting(hiringOrganization={'name':'Other'}))))
    def test_closed(self):self.assertIsNone(l.primary_record(l.normalize_record(posting()),html(posting())+b'This job is no longer available'))
    def test_missing_primary_record(self):self.assertIsNone(l.primary_record(l.normalize_record(posting()),b'Apply now'))
    def test_no_foreign_onsite(self):self.assertIsNone(l.normalize_record(posting(jobLocationType='ON_SITE',jobLocation={'address':{'addressCountry':'US'}})))
    def test_cached_probe_not_fetched_twice(self):
        url=next(iter(l.URLS));l._APPROVAL_CACHE[url]=[posting()]
        try:
            with patch.object(l,'read_feed') as call:
                self.assertEqual(len(l.collect({'url':url},None)['candidates']),1);call.assert_not_called()
        finally:l._APPROVAL_CACHE.clear()
class Approval(TestCase):
    def tearDown(self):l._APPROVAL_CACHE.clear()
    @patch('campus_gigs.licensed040.read_feed',return_value=[])
    def test_only_licensed_approved(self,read):
        other=JobSource.objects.create(name='Unknown',base_url='https://jobs.lever.co/example',access_method='lever')
        result=l.approve_batch(2);self.assertEqual(result['approved'],2);self.assertEqual(audit()['approved_sources'],2);other.refresh_from_db();self.assertFalse(other.enabled)
    @patch('campus_gigs.licensed040.read_feed',side_effect=l.PermissionMissing('Missing'))
    def test_no_notice_no_approval(self,read):
        self.assertEqual(l.approve_batch(2)['approved'],0);self.assertEqual(audit()['approved_sources'],0)
    @patch('campus_gigs.licensed040.read_feed',return_value=[])
    def test_owner_disabled_preserved(self,read):
        url=next(iter(l.URLS));s=JobSource.objects.create(name=l.URLS[url],base_url=url,access_method=l.PROVIDER);SourceEvidence037.objects.create(source=s,status='disabled');l.approve_batch(2);s.refresh_from_db();self.assertFalse(s.enabled)
