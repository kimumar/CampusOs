"""Runtime tests; require synthetic CWIC-enabled Django test configuration."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from .models import University,Department,AcademicUnit,AcademicMembership,AcademicCourse,CourseEnrollment,Circle,CircleMembership,UserBlock

class StudentEcosystem056(TestCase):
    def setUp(self):
        U=get_user_model();now=timezone.now()
        self.user=U.objects.create_user(email='student056@example.test',email_verified=True,paid_until=now+timedelta(days=2))
        self.other=U.objects.create_user(email='other056@example.test',email_verified=True,paid_until=now+timedelta(days=2))
        self.uni=University.objects.create(code='uni056',name='Synthetic university')
        other_uni=University.objects.create(code='other056',name='Another university')
        self.dep=Department.objects.create(code='dep056',name='Engineering')
        self.unit=AcademicUnit.objects.create(university=self.uni,department=self.dep,faculty='Engineering')
        self.otherunit=AcademicUnit.objects.create(university=other_uni,department=self.dep,faculty='Engineering')
        self.membership=AcademicMembership.objects.create(user=self.user,unit=self.unit,level='300',verified=True)
        self.client=APIClient();self.client.force_authenticate(self.user)
    def test_registry_scope_and_enrollment(self):
        c=AcademicCourse.objects.create(unit=self.unit,code='ENG101',title='Visible',session='2026/27')
        AcademicCourse.objects.create(unit=self.otherunit,code='ENG101',title='Other university',session='2026/27')
        CourseEnrollment.objects.create(member=self.membership,course=c)
        r=self.client.get('/api/v1/cwic/connect/registry/')
        self.assertEqual(r.status_code,200);self.assertTrue({'private','no-store'}.issubset({part.strip().lower() for part in r['Cache-Control'].split(',')}));self.assertNotIn('public',{part.strip().lower() for part in r['Cache-Control'].split(',')})
        self.assertEqual([i['title'] for i in r.data['results']],['Visible'])
        self.assertEqual(r.data['results'][0]['body'],'Verified enrollment')
        self.membership.verified=False;self.membership.save(update_fields=['verified'])
        self.assertEqual(self.client.get('/api/v1/cwic/connect/registry/').status_code,403)
    def test_recommendation_scope_and_blocks(self):
        public=Circle.objects.create(creator=self.other,title='Visible',department=self.dep,university=self.uni)
        Circle.objects.create(creator=self.other,title='Private',department=self.dep,university=self.uni,private=True)
        Circle.objects.create(creator=self.other,title='Other university',department=self.dep,university=self.otherunit.university)
        path='/api/v1/cwic/circles/recommendations/'
        self.assertEqual([i['id'] for i in self.client.get(path).data['results']],[public.pk])
        CircleMembership.objects.create(circle=public,user=self.user)
        self.assertEqual(self.client.get(path).data['results'],[])
        CircleMembership.objects.filter(circle=public,user=self.user).delete()
        UserBlock.objects.create(user=self.other,blocked=self.user)
        self.assertEqual(self.client.get(path).data['results'],[])

    def test_export_enrollments_remains_account_owned(self):
        from .models import AcademicMembership
        other_membership=AcademicMembership.objects.create(user=self.other,unit=self.otherunit,level='300',verified=True)
        own=AcademicCourse.objects.create(unit=self.unit,code='ENG101',title='Own',session='2026/27')
        other=AcademicCourse.objects.create(unit=self.otherunit,code='ENG101',title='Other',session='2026/27')
        CourseEnrollment.objects.create(member=self.membership,course=own)
        CourseEnrollment.objects.create(member=other_membership,course=other)
        r=self.client.get('/api/v1/cwic/privacy/export/?collection=course_enrollments')
        self.assertEqual(r.status_code,200);self.assertTrue({'private','no-store'}.issubset({part.strip().lower() for part in r['Cache-Control'].split(',')}));self.assertNotIn('public',{part.strip().lower() for part in r['Cache-Control'].split(',')})
        self.assertEqual([row['course_id'] for row in r.data['results']],[own.pk])
