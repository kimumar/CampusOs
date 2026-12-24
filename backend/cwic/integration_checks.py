"""Run only with the candidate Django app enabled in an isolated database."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from .models import University,Department,AcademicUnit,AcademicMembership,RepresentativeGrant,Announcement,Circle,DepartmentCompatibility,DomainEvent,JournalEntry
from .services import post_journal,record_event

class CwicIntegrationTests(TestCase):
    def setUp(self):
        now=timezone.now(); self.now=now
        self.u1=University.objects.create(code='u1',name='First'); self.u2=University.objects.create(code='u2',name='Second')
        self.d1=Department.objects.create(code='d1',name='Mechanical'); self.d2=Department.objects.create(code='d2',name='Mechatronics'); self.d3=Department.objects.create(code='d3',name='Other')
        self.a1=AcademicUnit.objects.create(university=self.u1,department=self.d1,faculty='Engineering')
        self.a2=AcademicUnit.objects.create(university=self.u2,department=self.d1,faculty='Engineering')
        self.a3=AcademicUnit.objects.create(university=self.u1,department=self.d2,faculty='Engineering')
        self.a4=AcademicUnit.objects.create(university=self.u1,department=self.d3,faculty='Engineering')
        self.student=self.make_user('student',self.a1,'300',False)
        self.rep=self.make_user('rep',self.a1,'300',True)
        self.client=APIClient()
    def make_user(self,name,unit,level,premium):
        u=get_user_model().objects.create_user(email=name+'@example.test',password='SyntheticTestOnly!452',email_verified=True,complimentary_lifetime=premium)
        AcademicMembership.objects.create(user=u,unit=unit,level=level,verified=True)
        return u
    def post(self,unit,level,title):
        return Announcement.objects.create(university=unit.university,unit=unit,level=level,publisher=self.rep,title=title,body='Example',expires_at=self.now+timedelta(days=1))
    def test_free_connect_strict_scope(self):
        self.post(self.a1,'300','allowed');self.post(self.a1,'400','wrong level');self.post(self.a2,'300','wrong university');self.post(self.a3,'300','wrong department')
        self.client.force_authenticate(self.student)
        response=self.client.get('/api/v1/cwic/connect/')
        self.assertEqual(response.status_code,200);self.assertEqual([r['title'] for r in response.data['results']],['allowed'])
    def test_publish_grant(self):
        self.client.force_authenticate(self.rep); url='/api/v1/cwic/connect/'
        self.assertEqual(self.client.post(url,{'title':'Test','body':'Body'},format='json').status_code,403)
        grant=RepresentativeGrant.objects.create(user=self.rep,unit=self.a1,level='300',expires_at=self.now+timedelta(days=1))
        self.assertEqual(self.client.post(url,{'title':'Test','body':'Body'},format='json').status_code,403)
        owner=get_user_model().objects.create_superuser(email='rep-review@example.test',password='SyntheticTestOnly!452')
        from accounts.owner_registry_r176 import configure_rep
        args={'user_id':str(self.rep.pk),'unit_id':self.a1.pk,'level':'300','role':'principal','operation':'authorize','expires_at':(self.now+timedelta(days=1)).isoformat()}
        configure_rep(owner,args,'Reviewed synthetic class grant')
        self.assertEqual(self.client.post(url,{'title':'Test','body':'Body','university':self.u2.pk,'level':'400'},format='json').status_code,201)
        row=Announcement.objects.get();self.assertEqual((row.university_id,row.unit_id,row.level),(self.u1.pk,self.a1.pk,'300'))
        configure_rep(owner,{**args,'operation':'revoke'},'Reviewed synthetic revocation')
        self.assertEqual(self.client.post(url,{'title':'Another','body':'Body'},format='json').status_code,403)
    def test_circle_free_access_and_compatibility(self):
        compatible=self.make_user('compatible',self.a3,'100',True); remote=self.make_user('remote',self.a2,'500',True);other=self.make_user('other',self.a4,'300',True)
        DepartmentCompatibility.objects.create(first=self.d1,second=self.d2,approved=True)
        DepartmentCompatibility.objects.create(first=self.d2,second=self.d3,approved=True)
        self.client.force_authenticate(self.rep);r=self.client.post('/api/v1/cwic/circles/',{'title':'Study','cross_university':True},format='json');self.assertEqual(r.status_code,201)
        url=f'/api/v1/cwic/circles/{r.data["id"]}/membership/'
        for user,code in [(self.student,201),(compatible,201),(remote,201),(other,404)]:
            self.client.force_authenticate(user);self.assertEqual(self.client.post(url).status_code,code)
        self.client.force_authenticate(compatible);self.assertEqual(self.client.post(url).status_code,200)
    def test_free_study_circle_completion_quota_and_paid_unlimited(self):
        from .models import CircleMembership,CircleSession,CircleCompletion
        self.client.force_authenticate(self.rep)
        created=self.client.post('/api/v1/cwic/circles/',{'title':'Weekly Study','cross_university':False},format='json')
        self.assertEqual(created.status_code,201)
        cid=created.data['id']
        CircleMembership.objects.get_or_create(circle_id=cid,user=self.student)
        first=CircleSession.objects.create(circle_id=cid,creator=self.rep,title='Free session 1',starts_at=self.now-timedelta(minutes=30),ends_at=self.now-timedelta(minutes=15))
        second=CircleSession.objects.create(circle_id=cid,creator=self.rep,title='Free session 2',starts_at=self.now-timedelta(minutes=30),ends_at=self.now-timedelta(minutes=15))
        self.client.force_authenticate(self.student)
        url=f'/api/v1/cwic/circles/{cid}/sessions/{first.pk}/complete/'
        self.assertEqual(self.client.post(url).status_code,201)
        self.assertEqual(self.client.post(url).status_code,200)
        blocked=self.client.post(f'/api/v1/cwic/circles/{cid}/sessions/{second.pk}/complete/')
        self.assertEqual(blocked.status_code,429)
        self.assertEqual(blocked.data['session_quota']['remaining'],0)
        # Academic Premium/complimentary access is not subject to the Free quota.
        third=CircleSession.objects.create(circle_id=cid,creator=self.rep,title='Paid session 1',starts_at=self.now-timedelta(minutes=30),ends_at=self.now-timedelta(minutes=15))
        fourth=CircleSession.objects.create(circle_id=cid,creator=self.rep,title='Paid session 2',starts_at=self.now-timedelta(minutes=30),ends_at=self.now-timedelta(minutes=15))
        self.client.force_authenticate(self.rep)
        self.assertEqual(self.client.post(f'/api/v1/cwic/circles/{cid}/sessions/{third.pk}/complete/').status_code,201)
        self.assertEqual(self.client.post(f'/api/v1/cwic/circles/{cid}/sessions/{fourth.pk}/complete/').status_code,201)
        self.assertEqual(CircleCompletion.objects.filter(user=self.student).count(),1)

    def test_free_creator_one_session_per_week_includes_scheduling_and_completion(self):
        from .models import CircleSession
        self.client.force_authenticate(self.student)
        circle=self.client.post('/api/v1/cwic/circles/',{'title':'Free Host Circle','cross_university':False},format='json')
        self.assertEqual(circle.status_code,201)
        cid=circle.data['id']
        start=timezone.now()+timedelta(hours=1)
        first=self.client.post(f'/api/v1/cwic/circles/{cid}/sessions/',{'title':'Weekly session','starts_at':start.isoformat(),'minutes':30},format='json')
        self.assertEqual(first.status_code,201)
        listed=self.client.get(f'/api/v1/cwic/circles/{cid}/sessions/')
        self.assertEqual(listed.data['session_quota']['remaining'],0)
        second=self.client.post(f'/api/v1/cwic/circles/{cid}/sessions/',{'title':'Extra session','starts_at':(start+timedelta(hours=2)).isoformat(),'minutes':30},format='json')
        self.assertEqual(second.status_code,429)
        session=CircleSession.objects.get(pk=first.data['id'])
        session.starts_at=timezone.now()-timedelta(minutes=30)
        session.ends_at=timezone.now()-timedelta(minutes=15)
        session.save(update_fields=['starts_at','ends_at'])
        completed=self.client.post(f'/api/v1/cwic/circles/{cid}/sessions/{session.pk}/complete/')
        self.assertEqual(completed.status_code,201)
        self.assertEqual(completed.data['session_quota']['remaining'],0)

    def test_finance_idempotency(self):
        kw=dict(reference='test',occurred_at=self.now,description='Payment',lines=[('cash',100,0),('deferred',0,100)])
        a=post_journal(**kw);b=post_journal(**kw);self.assertEqual(a.pk,b.pk);self.assertEqual(JournalEntry.objects.count(),1);self.assertEqual(a.lines.count(),2)
        with self.assertRaises(ValueError):post_journal(**dict(kw,lines=[('cash',200,0),('deferred',0,200)]))
    def test_event_idempotency(self):
        a=record_event(key='test',kind='test',payload={'id':1});b=record_event(key='test',kind='test',payload={'id':1});self.assertEqual(a.pk,b.pk)
        with self.assertRaises(ValueError):record_event(key='test',kind='test',payload={'id':2})

    def test_discussion_requires_current_membership(self):
        self.client.force_authenticate(self.rep)
        cid=self.client.post('/api/v1/cwic/circles/',{'title':'Study','cross_university':True},format='json').data['id']
        url=f'/api/v1/cwic/circles/{cid}/posts/'
        self.assertEqual(self.client.post(url,{'body':'Revision question'},format='json').status_code,201)
        self.client.force_authenticate(self.student)
        self.assertEqual(self.client.get(url).status_code,404)
        self.client.force_authenticate(self.rep)
        AcademicMembership.objects.filter(user=self.rep).update(verified=False)
        self.assertEqual(self.client.get(url).status_code,404)

    def test_session_completion_idempotent_and_early_denied(self):
        from .models import CircleSession,CircleCompletion
        self.client.force_authenticate(self.rep)
        cid=self.client.post('/api/v1/cwic/circles/',{'title':'Study','cross_university':True},format='json').data['id']
        s=CircleSession.objects.create(circle_id=cid,creator=self.rep,title='Focus',starts_at=self.now-timedelta(minutes=1),ends_at=self.now+timedelta(minutes=5))
        url=f'/api/v1/cwic/circles/{cid}/sessions/{s.pk}/complete/'
        self.assertEqual(self.client.post(url).status_code,404)
        s.starts_at=self.now-timedelta(minutes=20);s.ends_at=self.now-timedelta(minutes=1);s.save()
        self.assertEqual(self.client.post(url).status_code,201)
        self.assertEqual(self.client.post(url).status_code,200)
        self.assertEqual(CircleCompletion.objects.count(),1)

    def test_legal_acceptance_latest_only(self):
        from .models import PolicyDocument,PolicyAcceptance
        old=PolicyDocument.objects.create(key='terms',version=1,title='Terms',body='Old',published_at=self.now)
        latest=PolicyDocument.objects.create(key='terms',version=2,title='Terms',body='New',published_at=self.now)
        self.client.force_authenticate(self.student);url='/api/v1/cwic/policies/'
        self.assertEqual(self.client.post(url,{'id':old.pk},format='json').status_code,409)
        self.assertEqual(self.client.post(url,{'id':latest.pk},format='json').status_code,409)
        from .legal_digest_r19 import document_digest
        payload={'id':latest.pk,'document_sha256':document_digest(latest.key,latest.version,latest.title,latest.body)}
        self.assertEqual(self.client.post(url,payload,format='json').status_code,200)
        self.assertEqual(self.client.post(url,payload,format='json').status_code,200)
        self.assertEqual(PolicyAcceptance.objects.count(),1)

    def test_source_finance_reconciliation(self):
        from accounts.models import SubscriptionPayment
        from .finance051 import reconcile
        from .models import JournalLine
        now=timezone.now()
        p=SubscriptionPayment.objects.create(user=self.rep,plan='monthly',external_reference='synthetic-finance051',amount_ngn=1000,verified=True,verified_at=now-timedelta(days=40),service_starts_at=now-timedelta(days=40),service_ends_at=now-timedelta(days=10))
        first=reconcile(now=now);self.assertEqual(first['receipts'],1);self.assertEqual(first['recognitions'],1)
        self.assertEqual(reconcile(now=now)['receipts'],0)
        self.assertEqual(reconcile(now=now)['recognitions'],0)
        self.assertEqual(JournalLine.objects.get(entry__reference=f'recognized:{p.pk}',account='subscription_revenue').credit_kobo,100000)

    def test_audit_archive_owner_only(self):
        self.client.force_authenticate(self.student)
        response=self.client.get('/control/cwic/audit-package/')
        self.assertIn(response.status_code,(302,403))
        self.rep.is_staff=True;self.rep.is_superuser=True;self.rep.save(update_fields=['is_staff','is_superuser'])
        self.client.force_login(self.rep)
        r=self.client.get('/control/cwic/audit-package/')
        self.assertEqual(r.status_code,200)
        import zipfile,io,json,hashlib
        with zipfile.ZipFile(io.BytesIO(b''.join(r.streaming_content))) as z:
            for name,digest in json.loads(z.read('SHA256_MANIFEST.json')).items():self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),digest)
