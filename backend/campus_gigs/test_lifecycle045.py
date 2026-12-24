from datetime import timedelta
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from .models import JobSource, JobOpportunity, JobCandidate
from .engine036 import refresh, screen
from .automation035 import board_config
from .lifecycle045 import run, compact_outcome
class Lifecycle045Tests(TestCase):
    def setUp(self):
        self.s=JobSource.objects.create(name='Test045',base_url='https://jobs.lever.co/test045',access_method='lever',enabled=True,distribution_permitted=True,terms_checked_at=timezone.now())
        self.row={'source_id':'one','title':'Junior assistant','employer':'Test045','application_url':'https://jobs.lever.co/test045/one','location':'Remote - Worldwide','workplace_type':'remote','_screening_description':'No experience required. Applicants from Nigeria welcome.'}
    def job(self,key,deadline):
        return JobOpportunity.objects.create(source=self.s,external_job_id=key,title='Junior assistant',employer='Test045',arrangement='remote',application_url='https://jobs.lever.co/test045/'+key,active=True,deadline=deadline)
    def test_unknown_pay_publishes_with_marker(self):
        with patch('campus_gigs.engine036.collect',return_value={'candidates':[self.row],'errors':[]}),patch('campus_gigs.engine036.Transport.public_page',return_value=b'<html>Apply for this role</html>'):
            result=refresh(self.s,20)
        self.assertEqual(result['published'],1,msg=str(result));j=self.s.jobs.get();self.assertFalse(j.paid_confirmed);self.assertEqual(j.compensation,'Compensation not disclosed');self.assertEqual(j.verification036.evidence['compensation_status'],'undisclosed')
    def test_expired_delete_and_fresh_preserve(self):
        a=self.job('expired',timezone.now()-timedelta(days=1));b=self.job('fresh',timezone.now()+timedelta(days=1));stats=run(backup=lambda now:True);self.assertEqual(stats.get('jobs_deleted'),1,msg=str(stats));self.assertFalse(JobOpportunity.objects.filter(pk=a.pk).exists());self.assertTrue(JobOpportunity.objects.filter(pk=b.pk).exists())
    def test_no_deletion_when_backup_fails(self):
        a=self.job('expired',timezone.now()-timedelta(days=1))
        def fail(now):raise OSError('backup unavailable')
        stats=run(backup=fail);self.assertEqual(stats['errors'],1);self.assertTrue(JobOpportunity.objects.filter(pk=a.pk).exists())
    def test_preview_no_mutation(self):
        a=self.job('expired',timezone.now()-timedelta(days=1));self.assertEqual(run(dry_run=True)['jobs_due'],1);self.assertTrue(JobOpportunity.objects.filter(pk=a.pk).exists())
    def test_owner_rejection_not_compacted(self):
        c=JobCandidate.objects.create(source_name=self.s.name,source_id='one',title='Junior assistant',employer='Test045',application_url=self.row['application_url'],review_status='rejected');self.assertFalse(compact_outcome(c,'unpaid',self.row));c.refresh_from_db();self.assertEqual(c.review_status,'rejected')
