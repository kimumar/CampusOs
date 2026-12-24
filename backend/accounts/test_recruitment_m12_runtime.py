from django.test import TestCase
from django.contrib.auth import get_user_model
from cwic.models import University, Department, AcademicUnit, AcademicMembership
from .business_m09 import publish
from .business_rules_m09 import defaults
from .recruitment_m12 import apply,review,withdraw,student_application

class RecruitmentRuntime(TestCase):
    @classmethod
    def setUpTestData(cls):
        U=get_user_model();cls.owner=U.objects.create_user(email='screen-owner@example.test',password='SyntheticOnly!23',is_staff=True,is_superuser=True,email_verified=True)
        cls.student=U.objects.create_user(email='screen-student@example.test',password='SyntheticOnly!23',email_verified=True)
        cls.other=U.objects.create_user(email='screen-other@example.test',password='SyntheticOnly!23',email_verified=True)
        u=University.objects.create(code='screen-u',name='Synthetic University');d=Department.objects.create(code='screen-d',name='Synthetic Department');unit=AcademicUnit.objects.create(university=u,department=d,faculty='Synthetic')
        for user in (cls.student,cls.other):AcademicMembership.objects.create(user=user,unit=unit,level='100',verified=True)
        p=defaults();p['founding_university_ids']=[u.pk];p['reserve_positions']=1;publish(cls.owner,p,'Synthetic test mapping',0)
    def test_screening_requires_age_and_owner(self):
        a=apply(self.student,'lead','Test application',True)
        with self.assertRaises(PermissionError):review(self.student,a.pk,'shortlisted',75,'Denied',False)
        review(self.owner,a.pk,'shortlisted',75,'Interview',False)
        with self.assertRaises(ValueError):review(self.owner,a.pk,'reserve',80,'No age review',False)
        review(self.owner,a.pk,'reserve',80,'Verified age',True)
        self.assertEqual(student_application(self.student)['application']['state'],'reserve')
        self.assertIsNone(student_application(self.other)['application'])
    def test_withdraw_no_reapplication(self):
        a=apply(self.student,'lead','Test application',True);withdraw(self.student,a.pk)
        self.assertEqual(student_application(self.student)['application']['state'],'withdrawn')
        with self.assertRaises(ValueError):apply(self.student,'lead','Repeated',True)
