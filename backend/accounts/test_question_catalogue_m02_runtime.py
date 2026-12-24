from django.test import TestCase, override_settings
from unittest.mock import patch
from rest_framework.test import APIClient
from cwic.models import University, Department, AcademicUnit, AcademicCourse, AcademicMembership, CourseEnrollment
from .models import StudentUser, InstitutionalQuestionM02

@override_settings(CW_TRUST_ENABLED=False, CWIC_CANDIDATE_ENABLED=False)
class QuestionCatalogueRuntime(TestCase):
    def setUp(self):
        for target in ('accounts.question_catalogue_m02.pending_required','accounts.remote_enforcement_m11_r36.pending_required'):
            p=patch(target,return_value=False);p.start();self.addCleanup(p.stop)
        self.user=StudentUser.objects.create_user(email='catalogue@example.test',email_verified=True,password='SyntheticOnlyM02!',complimentary_lifetime=True)
        self.author=StudentUser.objects.create_user(email='owner-question@example.test',email_verified=True,password='SyntheticOnlyM02!')
        u=University.objects.create(code='synthetic-u',name='Synthetic University')
        d=Department.objects.create(code='synthetic-d',name='Synthetic Department')
        unit=AcademicUnit.objects.create(university=u,department=d,faculty='Science')
        self.course=AcademicCourse.objects.create(unit=unit,code='SYN101',title='Synthetic topic',session='2026')
        self.member=AcademicMembership.objects.create(user=self.user,unit=unit,level='100',verified=True)
        self.enrollment=CourseEnrollment.objects.create(member=self.member,course=self.course,active=True)
        self.q=InstitutionalQuestionM02.objects.create(course=self.course,topic='Topic',question='Synthetic question?',options=['A','B','C','D'],correct_index=1,explanation='Synthetic explanation',source='Synthetic test fixture',permission_evidence_sha256='a'*64,permission_note='Synthetic fixture',state='published',created_by=self.author)
        self.api=APIClient();self.api.force_authenticate(user=self.user)
    def test_catalogue_hides_answer_and_permission_record(self):
        r=self.api.get('/api/v1/auth/academic/questions/');self.assertEqual(r.status_code,200)
        self.assertEqual(r.data['questions'][0]['id'],self.q.pk)
        self.assertNotIn('correct_index',r.data['questions'][0]);self.assertNotIn('permission_evidence_sha256',r.data['questions'][0])
    def test_scoring_and_revocation(self):
        path='/api/v1/auth/academic/questions/score/'
        payload={'ids':[self.q.pk],'answers':{str(self.q.pk):1}}
        self.assertEqual(self.api.post(path,payload,format='json').data['correct'],1)
        self.q.state='revoked';self.q.save(update_fields=['state'])
        self.assertEqual(self.api.post(path,payload,format='json').status_code,409)
    def test_inactive_enrollment_denied(self):
        self.enrollment.active=False;self.enrollment.save(update_fields=['active'])
        self.assertEqual(self.api.get('/api/v1/auth/academic/questions/').data['questions'],[])
    def test_free_account_has_metered_practice(self):
        self.user.complimentary_lifetime=False;self.user.save(update_fields=['complimentary_lifetime'])
        self.assertEqual(self.api.get('/api/v1/auth/academic/questions/').status_code,200)
        r=self.api.post('/api/v1/auth/academic/questions/score/',{'ids':[self.q.pk],'answers':{str(self.q.pk):1}},format='json')
        self.assertEqual(r.status_code,200);self.assertTrue(r.data['quota']['limited'])
