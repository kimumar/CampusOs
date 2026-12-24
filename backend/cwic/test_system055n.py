from datetime import timedelta
import json
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from .models import University,Department,AcademicUnit,AcademicMembership,Announcement,Circle,CircleMembership,PolicyDocument,Opportunity,PublishingGrant,UserBlock
from .community055n import issue
from .registry055n import apply_registry
from .registry_rules055n import reviewed_rows

class System055n(TestCase):
    def setUp(self):
        U=get_user_model();now=timezone.now();self.now=now
        self.a=U.objects.create_user(email='a055n@example.test',email_verified=True,paid_until=now+timedelta(days=3))
        self.b=U.objects.create_user(email='b055n@example.test',email_verified=True,paid_until=now+timedelta(days=3))
        self.c=U.objects.create_user(email='c055n@example.test',email_verified=True,trial_started_at=now,trial_expires_at=now+timedelta(days=3))
        self.admin=U.objects.create_superuser(email='admin055n@example.test',password='synthetic-password')
        self.uni=University.objects.create(code='uni055n',name='Synthetic Uni');self.dep=Department.objects.create(code='dep055n',name='Engineering')
        self.unit=AcademicUnit.objects.create(university=self.uni,department=self.dep,faculty='Engineering')
        for user in (self.a,self.b):AcademicMembership.objects.create(user=user,unit=self.unit,level='300',verified=True)
        self.circle=Circle.objects.create(creator=self.a,title='Synthetic circle',department=self.dep,university=self.uni)
        for user in (self.a,self.b):CircleMembership.objects.create(circle=self.circle,user=user)
        self.client=APIClient();self.client.force_authenticate(self.a)
    def test_scoped_search(self):
        Announcement.objects.create(university=self.uni,unit=self.unit,level='300',title='Synthetic notice',body='Synthetic',publisher=self.a,expires_at=self.now+timedelta(days=1))
        other=University.objects.create(code='other055n',name='Other')
        Announcement.objects.create(university=other,title='Synthetic private',body='Synthetic',publisher=self.b,expires_at=self.now+timedelta(days=1))
        rows=self.client.get('/api/v1/cwic/search/?q=synthetic').data['results']
        self.assertIn('Synthetic notice',[r['title'] for r in rows]);self.assertNotIn('Synthetic private',[r['title'] for r in rows])
    def test_trial_no_opportunities(self):
        Opportunity.objects.create(title='Synthetic award',source_url='https://example.test/a',evidence='Synthetic',verified_at=self.now,published=True,category='scholarship')
        self.client.force_authenticate(self.c)
        self.assertEqual(self.client.get('/api/v1/cwic/opportunities/recommendations/').status_code,403)
        self.assertFalse(any(r['kind']=='opportunity' for r in self.client.get('/api/v1/cwic/search/?q=synthetic').data['results']))
    def test_optional_consent_separate(self):
        p=PolicyDocument.objects.create(key='optional-example',title='Optional',body='Example',version=1,published_at=self.now)
        root='/api/v1/cwic/privacy/consents/'
        self.assertEqual(self.client.post('/api/v1/cwic/policies/',{'id':p.pk},format='json').status_code,404)
        self.assertEqual(self.client.post(root,{'id':p.pk,'granted':True},format='json').status_code,200)
        self.assertTrue(self.client.get(root).data['results'][0]['granted'])
        self.assertEqual(self.client.post(root,{'id':p.pk,'granted':False},format='json').status_code,200)
        self.assertFalse(self.client.get(root).data['results'][0]['granted'])
        self.client.force_authenticate(self.b);self.assertFalse(self.client.get(root).data['results'][0]['granted'])
    def test_optional_consent_stale_account_denied(self):
        p=PolicyDocument.objects.create(key='optional-example',title='Optional',body='Example',version=1,published_at=self.now)
        root='/api/v1/cwic/privacy/consents/'
        self.assertEqual(self.client.post(root,{'id':p.pk,'granted':True},format='json').status_code,200)
        get_user_model().objects.filter(pk=self.a.pk).update(is_active=False)
        self.assertEqual(self.client.post(root,{'id':p.pk,'granted':False},format='json').status_code,403)
        self.assertEqual(self.client.get(root).status_code,403)

    def test_rep_single_use(self):
        g=PublishingGrant.objects.create(user=self.a,university=self.uni,kind='class',unit=self.unit,level='300',active=False,expires_at=self.now+timedelta(days=2))
        with self.assertRaises(ValueError):issue(self.admin,g.pk)
        path='/api/v1/cwic/connect/claim-invitation/'
        self.client.force_authenticate(self.b);self.assertEqual(self.client.post(path,{'token':'synthetic'},format='json').status_code,403)
        self.client.force_authenticate(self.a);self.assertEqual(self.client.post(path,{'token':'synthetic'},format='json').status_code,403)
    def test_mentorship_participants(self):
        path=f'/api/v1/cwic/circles/{self.circle.pk}/mentorship/'
        r=self.client.post(path,{'action':'request','account_id':str(self.b.pk),'objective':'Calculus'},format='json')
        self.assertEqual(r.status_code,201);pid=r.data['id']
        self.assertEqual(self.client.post(path,{'action':'accept','id':pid},format='json').status_code,409)
        self.client.force_authenticate(self.b);self.assertEqual(self.client.post(path,{'action':'accept','id':pid},format='json').status_code,200)
        UserBlock.objects.create(user=self.b,blocked=self.a)
        self.assertEqual(self.client.get(path).data['results'],[])
    def test_registry_additive(self):
        data={'university':{'code':'uni055n','name':'Synthetic Uni'},'courses':[{'department_code':'dep055n','department_name':'Engineering','faculty':'Engineering','course_code':'ENG101','title':'Intro','session':'2026/27'}]}
        raw=json.dumps(data).encode();digest=reviewed_rows(raw)[2]
        self.assertEqual(apply_registry(raw,digest)['created_courses'],1)
        self.assertEqual(apply_registry(raw,digest)['created_courses'],0)
        data['courses'][0]['title']='Changed';raw=json.dumps(data).encode()
        with self.assertRaises(ValueError):apply_registry(raw,reviewed_rows(raw)[2])

    def test_mentorship_milestone_scope056(self):
        from .models import Mentorship055n
        row=Mentorship055n.objects.create(circle=self.circle,learner=self.a,mentor=self.b,objective='Calculus',status='accepted')
        path=f'/api/v1/cwic/circles/{self.circle.pk}/mentorship/{row.pk}/milestones/'
        self.client.force_authenticate(self.b)
        created=self.client.post(path,{'title':'Complete practice problems'},format='json')
        self.assertEqual(created.status_code,201);ident=created.data['id']
        self.assertEqual(self.client.post(path,{'id':ident,'completed':True},format='json').status_code,403)
        self.client.force_authenticate(self.a)
        self.assertEqual(self.client.post(path,{'id':ident,'completed':True},format='json').status_code,200)
        self.assertTrue(self.client.get(path).data['results'][0]['completed'])
        self.client.force_authenticate(self.c)
        self.assertEqual(self.client.get(path).status_code,404)
        self.client.force_authenticate(self.a)
        UserBlock.objects.create(user=self.b,blocked=self.a)
        self.assertEqual(self.client.get(path).status_code,404)
