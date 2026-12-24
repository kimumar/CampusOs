"""Isolated native acceptance fixtures; no real publisher or model requests."""
from datetime import timedelta
from hashlib import sha256
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from .models import JobSource, JobOpportunity, JobCandidate, CareerCategory, MaintenanceRun, SourceEvidence037
from .models036 import JobVerification036
from .engine036 import audit
from .intelligence037 import summary
from .automation_control035 import retry_due_at,due
from cwic.models import ResourceAdmissionR119

@override_settings(CW_OWNER_MFA_REQUIRED=False)
class OwnerVisibilityM42B(TestCase):
    def setUp(self):
        self.now=timezone.now();self.source=JobSource.objects.create(name='M42B synthetic',base_url='https://example.test/feed',access_method='json',enabled=True,distribution_permitted=True,terms_checked_at=self.now)
        self.owner=get_user_model().objects.create_user(email='m42b-owner@example.test',password='Synthetic!42Bonly',email_verified=True,is_staff=True,is_superuser=True)
        self.staff=get_user_model().objects.create_user(email='m42b-staff@example.test',password='Synthetic!42Bonly',email_verified=True,is_staff=True)
        self.student=get_user_model().objects.create_user(email='m42b-student@example.test',password='Synthetic!42Bonly',email_verified=True)
    def job(self,ident,verified=True,stamp=None,**kwargs):
        stamp=stamp or self.now
        data=dict(source=self.source,external_job_id=ident,title='Part-time Support Internship',employer='Synthetic',application_url='https://example.test/job/'+ident,arrangement='remote',active=True,undergraduate_eligible=True,paid_confirmed=True,nigeria_eligibility_status='confirmed',last_verified=stamp,published_at=stamp)
        data.update(kwargs);j=JobOpportunity.objects.create(**data)
        if verified:
            digest=sha256(ident.encode()).hexdigest();JobVerification036.objects.create(job=j,canonical_hash=digest,fingerprint=digest,observed_at=stamp,evidence={'http_verified':True,'compensation_status':'paid','assessment047':{'student_work_r242':{'role_types':['internship','part_time'],'conflicts':[]},'dimensions':{'beginner':'supported'}}})
        return j
    def test_catalogue_scope_distinct_join_stale_and_expiry(self):
        a=self.job('valid');b=self.job('potential',nigeria_eligibility_status='potential');c=self.job('unknown',nigeria_eligibility_status='unknown',nigeria_eligible=True)
        a.categories.add(CareerCategory.objects.create(slug='software',name='Software'),CareerCategory.objects.create(slug='it-support',name='IT support'))
        self.job('stale',stamp=self.now-timedelta(days=15));self.job('not-verified',verified=False);self.job('expired',deadline=self.now);self.job('excluded',nigeria_eligibility_status='excluded');self.job('closed',reported_closed=True)
        d=self.job('rejected');JobCandidate.objects.create(source_name=self.source.name,source_id=d.external_job_id,title=d.title,employer=d.employer,review_status='rejected')
        out=audit(dashboard_limit=100,now=self.now);self.assertEqual(out['active_qualifying_distinct'],3);self.assertEqual(out['dashboard_window']['verified_identity_count'],3);self.assertEqual(out['nigeria'],{'confirmed':1,'potential':1,'unknown':1});self.assertEqual(out['department_family_coverage']['computing'],1);self.assertEqual(out['dashboard_window']['roles']['internship'],3)
        small=audit(dashboard_limit=2,now=self.now);self.assertTrue(small['dashboard_window']['truncated']);self.assertEqual(small['dashboard_window']['verified_identity_count'],3)
        SourceEvidence037.objects.create(source=self.source,permission_expires=self.now);self.assertEqual(audit(dashboard_limit=100,now=self.now)['active_qualifying_distinct'],0)
    def test_owner_only_html_live_and_csv_and_no_model(self):
        url=reverse('cw_job_intelligence035');self.job('valid')
        for user in (self.staff,self.student):
            self.client.force_login(user)
            for query in ({},{'live':'1'},{'duplicate_review':'1'},{'export':'csv'}):self.assertIn(self.client.get(url,query).status_code,(302,403))
            self.assertIn(self.client.post(url,{'action':'refresh'}).status_code,(302,403))
        self.client.force_login(self.owner)
        with patch('cwic.career_ai_r139.recover',side_effect=AssertionError('Model call')),patch('campus_gigs.intelligence037.Transport',side_effect=AssertionError('Network call')):
            response=self.client.get(url);self.assertEqual(response.status_code,200);self.assertContains(response,'Deterministic and optional inference telemetry');self.assertIn('no-store',response['Cache-Control']);self.assertEqual(self.client.get(url,{'live':'1'}).status_code,200)
    def test_recorded_meters_retry_and_backlog(self):
        day=int(self.now.timestamp())//86400
        ResourceAdmissionR119.objects.create(key='career-model-seconds-r139:gigs',window=day,reserved_bytes=240)
        MaintenanceRun.objects.create(task='gigs044_recovery',status='partial',finished_at=self.now,details={'scan_cursor_r101':3,'counters':{'selected':4,'assessed_candidates047':0,'scan_rows_r101':7,'published':0}})
        event=MaintenanceRun.objects.create(task='gigs035_source',status='failed',started_at=self.now,finished_at=self.now,details={'source_id':self.source.pk,'failures':2})
        self.assertEqual(retry_due_at(event),self.now+timedelta(hours=4));self.assertFalse(due(self.source,event,self.now,force=True))
        with patch('cwic.career_ai_r139.enabled',return_value=False):out=summary(dashboard=True,now=self.now)
        self.assertEqual(out['backlog_visibility']['assessed'],0);self.assertEqual(out['backlog_visibility']['committed_cursor'],3);self.assertEqual(out['optional_processing']['gigs']['reservation_count'],2);self.assertIsNone(out['optional_processing']['gigs']['actual_attempts']);self.assertIsNone(out['optional_processing']['opportunities']['reserved_seconds'])
