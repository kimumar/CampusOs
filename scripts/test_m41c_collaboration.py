import unittest
from pathlib import Path
from cwic.notice_rules055c import suggest,material_projection
from cwic.class_rules_r182 import token_digest,join_allowed

class Collaboration(unittest.TestCase):
 def test_explicit_assignment(self):
  p=suggest('Assignment','Course: PHY 101. Deadline: 2027-01-05 10:00 WAT');self.assertEqual(p['suggested_deadline'],'2027-01-05T10:00:00+01:00');self.assertEqual(p['suggested_course_code'],'PHY101');self.assertTrue(p['requires_student_confirmation']);self.assertIsNone(p['suggested_start'])
 def test_start_not_deadline(self):
  p=suggest('Test','Starts at 2027-01-05 10:00 WAT');self.assertEqual(p['suggested_start'],'2027-01-05T10:00:00+01:00');self.assertIsNone(p['suggested_deadline'])
 def test_uncertain(self):
  for body in ['Deadline: 2027-01-05 10:00 WAT or 2027-01-06 11:00 WAT','Deadline: 2027-01-05 10:00 WAT tentative','Deadline: 2027-01-05 10:00 GMT','Deadline: tomorrow','Deadline: 2027-02-30 10:00 WAT','Deadline: 2027-01-05 10:00 WAT cancelled','Deadline: 2027-01-05 10:00 WAT or 11:00']:
   with self.subTest(body=body):self.assertIsNone(suggest('Assignment',body)['suggested_deadline'])
 def test_revision(self):
  a=material_projection(1,2,'<script>not executable</script>');self.assertFalse(a['verified_academic_evidence']);self.assertTrue(a['requires_student_confirmation']);self.assertEqual(a['text'],'<script>not executable</script>');self.assertEqual(a,material_projection(1,2,a['text']));self.assertNotEqual(a['revision'],material_projection(2,2,a['text'])['revision']);self.assertNotEqual(a['revision'],material_projection(1,2,'changed')['revision'])
 def test_material_bounds(self):
  for args in [(True,2,'x'),(0,2,'x'),(1,-2,'x'),(1,2,''),(1,2,' '*2001),(1,2,'x'*2001),(1,2,'x\x00')]:
   with self.subTest(args=args):self.assertRaises(ValueError,material_projection,*args)
 def test_invite(self):
  self.assertEqual(len(token_digest('a'*43)),64);self.assertRaises(ValueError,token_digest,'a'*42);self.assertRaises(ValueError,join_allowed,None,(1,'100'),False)
 def test_browser_and_mobile_confirmation(self):
  root=Path(__file__).resolve().parents[1];read=lambda p:(root/p).read_text()
  js=read('backend/accounts/static/accounts/study_material_r143.js');self.assertIn('root.confirm(',js);self.assertIn('await reload()',js);self.assertIn('deleted_notes',js);self.assertIn('if(authorize&&!await authorize())',js)
  dart=read('mobile/lib/screens/campus_network050.dart');self.assertIn('if(accepted!=true||!current())return',dart);self.assertIn('createOnly:true',dart);self.assertIn('fresh[\'revision\']!=reviewed[\'revision\']',dart)
 def test_shared_handlers(self):
  root=Path(__file__).resolve().parents[1];web=(root/'backend/accounts/collaboration_web_r241.py').read_text();self.assertIn('@student_route',web);self.assertIn('@csrf_protect',web);self.assertIn('_marker_valid(request)',web);self.assertIn('collaboration.material_preview_data',web);self.assertIn('community052.join_invite_data',web)
if __name__=='__main__':unittest.main()
