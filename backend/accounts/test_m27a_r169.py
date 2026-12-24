"""Staged ORM tests: canonical preference, own-account safety and immutable quote admission."""
from django.test import TestCase
from django.contrib.auth import get_user_model
from cwic.models import University, AcademicMembership
from .university_preference_m27a import set_selection,student_match,selection
from .university_ad_pricing_m27a import quote_for_submission,require_sellable,validate_invoice
from .models import StudentProfile
from rest_framework.test import APIClient

class M27AUniversityPreferenceTests(TestCase):
 def setUp(self):
  U=get_user_model();self.u=U.objects.create_user(email='uad-r169@example.test',password='synthetic',email_verified=True);self.other=U.objects.create_user(email='uad-other-r169@example.test',password='synthetic',email_verified=True)
  self.a=University.objects.create(code='r169-a',name='Synthetic A');self.b=University.objects.create(code='r169-b',name='Synthetic B');self.c=University.objects.create(code='r169-c',name='Synthetic C')
 def quote(self):
  q=quote_for_submission([self.a.pk,self.b.pk]);return {'terms':{'kind':'event','amount_kobo':q['amount_kobo'],'days':5},'university':q['university_ids'][0],'university_ids':q['university_ids'],'university_ad_quote':q}
 def test_free_change_and_clear(self):
  d=self.quote();self.assertFalse(student_match(self.u,d));set_selection(self.u,self.a.pk);self.assertTrue(student_match(self.u,d));set_selection(self.u,self.b.pk);self.assertTrue(student_match(self.u,d));set_selection(self.u,self.c.pk);self.assertFalse(student_match(self.u,d));set_selection(self.u,None);self.assertFalse(student_match(self.u,d));self.assertFalse(AcademicMembership.objects.filter(user=self.u).exists())
 def test_invalid_selection_does_not_change(self):
  set_selection(self.u,self.a.pk)
  for value in (True,'1',2**62):
   with self.assertRaises(ValueError):set_selection(self.u,value)
  self.assertEqual(selection(self.u)['selected_university_id'],self.a.pk)
 def test_account_isolation(self):
  set_selection(self.other,self.b.pk);client=APIClient();client.force_authenticate(user=self.u)
  path='/api/v1/auth/university-preference/'
  self.assertEqual(client.patch(path,{'university_id':self.a.pk,'user_id':self.other.pk},format='json').status_code,400)
  self.assertEqual(client.patch(path,{'university_id':self.a.pk},format='json').status_code,200)
  self.assertEqual(StudentProfile.objects.get(user=self.other).selected_university_id,self.b.pk)
 def test_quote_can_bind_existing_targets(self):
  d=self.quote();require_sellable(d);self.assertEqual(validate_invoice(d,{'total_kobo':900000,'university_ad_quote':d['university_ad_quote']}),d['university_ad_quote'])
