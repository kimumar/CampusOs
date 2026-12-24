from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from cwic.models import University, Department, AcademicUnit, AcademicMembership
from .models import (StudentUser, CommunityAmbassadorCohortM48A as Cohort,
 CommunityAmbassadorMembershipM48A as Member, CommunityOutreachEventM48C as Event,
 CommunityOutreachAttendanceM48C as Attendance, GrowthConsentM03, GrowthFocusM03,
 GrowthCampaignM03, GrowthCampaignAttributionM03)
from .community_ambassador_rules_m48a import CONSENT_VERSION,CONSENT_SHA256
from .community_outreach_rules_m48c import CONSENT_DIGEST
from .community_outreach_reporting_m48c import outreach_report,focus_retention

@override_settings(CW_TRUST_ENABLED=False,CWIC_CANDIDATE_ENABLED=False)
class OutreachR323(TestCase):
 def setUp(self):
  self.now=timezone.now(); self.owner=StudentUser.objects.create_superuser(email='owner-r323@example.test',password='SyntheticR323!')
  self.uni=University.objects.create(code='r323',name='Test university');self.other=University.objects.create(code='r323-other',name='Other university')
  self.unit=AcademicUnit.objects.create(university=self.uni,department=Department.objects.create(code='r323-dept',name='Department'),faculty='Test')
  self.otherunit=AcademicUnit.objects.create(university=self.other,department=Department.objects.create(code='r323-other-dept',name='Other department'),faculty='Test')
  self.cohort=Cohort.objects.create(university=self.uni,region='Test',capacity=20,enabled=True,changed_by=self.owner)
 def student(self,n,unit=None):
  u=StudentUser.objects.create_user(email=f'r323-{n}@example.test',password='SyntheticR323!',email_verified=True)
  AcademicMembership.objects.create(user=u,unit=unit or self.unit,verified=True,level='100');return u
 def event(self,u,n):
  m=Member.objects.create(user=u,cohort=self.cohort,academic_unit=self.unit,consent_version=CONSENT_VERSION,consent_sha256=CONSENT_SHA256,consent_text='fixture')
  start=self.now-timedelta(days=2)
  return Event.objects.create(membership=m,scope='department',kind='outreach',title='Fixture',venue='Fixture',starts_at=start,ends_at=start+timedelta(hours=2),capacity=10,state='approved',checkin_token=f'{n:032x}',reviewed_by=self.owner,reviewed_at=start-timedelta(days=1))
 def test_department_scope_and_anonymous_rank(self):
  attendee=self.student(99); outsider=self.student(98,self.otherunit)
  for n in range(5):
   e=self.event(self.student(n),n+1)
   a=Attendance.objects.create(event=e,user=attendee,consent_sha256=CONSENT_DIGEST);Attendance.objects.filter(pk=a.pk).update(recorded_at=e.starts_at+timedelta(minutes=1))
   b=Attendance.objects.create(event=e,user=outsider,consent_sha256='0'*64);Attendance.objects.filter(pk=b.pk).update(recorded_at=e.starts_at+timedelta(minutes=2))
  r=outreach_report(self.owner,self.uni,self.now,self.unit.department.code)
  self.assertEqual(r['departments'][0]['events'],5);self.assertEqual(r['departments'][0]['checkins'],5);self.assertEqual(r['departments'][0]['participants'],1)
  self.assertEqual(r['leaderboard']['ranks'],[{'rank':1,'events':1,'checkins':1,'tied':5}]);self.assertTrue(outreach_report(self.owner,self.other,self.now)['leaderboard']['suppressed'])
  with self.assertRaises(ValueError):outreach_report(self.owner,self.uni,self.now,self.otherunit.department.code)
  with self.assertRaises(PermissionError):outreach_report(attendee,self.uni,self.now)
 def test_retention_observation_not_churn(self):
  p=self.student(1);a=self.student(2);b=self.student(3);c=self.student(4);joined=self.now-timedelta(days=40)
  camp=GrowthCampaignM03.objects.create(code='a'*32,promoter=p,unit=self.unit,level='100',role='ambassador',title='Fixture',expires_at=self.now+timedelta(days=1))
  for u in (p,a,b,c):
   row=GrowthCampaignAttributionM03.objects.create(user=u,campaign=camp);GrowthCampaignAttributionM03.objects.filter(pk=row.pk).update(created_at=joined)
  GrowthConsentM03.objects.create(user=a,opted_in=True,consent_changed_at=joined,next_review_at=self.now)
  GrowthConsentM03.objects.create(user=b,opted_in=True,consent_changed_at=self.now-timedelta(days=1),next_review_at=self.now)
  for d in (7,30):
   t=joined+timedelta(days=d,hours=1);GrowthFocusM03.objects.create(user=a,started_at=t-timedelta(minutes=25),finished_at=t,study_day=t.date(),state='complete',credited_minutes=25)
  r=focus_retention(self.owner,self.uni,self.now);self.assertEqual([(x['mature'],x['observable'],x['returned'],x['unknown']) for x in r],[(3,1,1,2),(3,1,1,2)])
