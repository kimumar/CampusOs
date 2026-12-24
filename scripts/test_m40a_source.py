"""Focused portable integration contract; not Flutter runtime evidence."""
import unittest, pathlib, json, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
def read(p):return (ROOT/p).read_text()
class M40A(unittest.TestCase):
 def test_template_script_order(self):
  s=read('backend/accounts/templates/accounts/student_web_r133.html')
  self.assertLess(s.index('visual_preview_r182.js'),s.index('academic_visual_m40a.js'));self.assertLess(s.index('academic_numeric_r211.js'),s.index('academic_visual_m40a.js'));self.assertLess(s.index('academic_visual_m40a.js'),s.index('chat_ui_r161.js'))
  s=read('backend/accounts/templates/accounts/chat_r161.html');self.assertIn('cw-chat-numeric-visual',s);self.assertIn('xunit=s',s)
 def test_mobile_local_path_before_post(self):
  s=read('mobile/lib/screens/campus_ai_r161.dart');p=s[s.index('Future<void> _renderLocalAcademicVisual'):s.index('Map<String,dynamic>? liveCareer,liveDrawing')];self.assertIn('AuthApi.requireProtectedStudyAccess()',p);self.assertIn('requireCurrent',p);self.assertIn('await _refresh(n)',p);self.assertIn('AuthApi.canOpenAdvancedAiOnline',p);self.assertIn('AcademicVisualM40A.build',p);self.assertNotIn('_chatTurn',p);self.assertNotIn('campusAiChatR161',p)
  p=s[s.index('Future<void> _send('):];self.assertLess(p.index('AcademicVisualM40A.request(q)'),p.index('ChatHistoryR161.size'))
 def test_clear_lifecycle_and_preview(self):
  s=read('mobile/lib/screens/campus_ai_r161.dart');self.assertIn('localVisualChat==selected&&localVisualInput==question.text.trim()&&careerAccess&&AuthApi.canOpenAdvancedAiOnline',s)
  for x in ['void _clear()','void _policy()','Future<void> _reopen(']:self.assertIn('_clearLocalVisual()',s[s.index(x):s.index(x)+1000])
  s=read('backend/accounts/static/accounts/chat_ui_r161.js');self.assertIn('function clearNumericOutput()',s);self.assertIn("$('numeric-visual').replaceChildren()",s);self.assertIn("clearNumeric();paid=false;",s)
 def test_renderers_are_existing_and_no_compute_transport(self):
  for p,scalar,renderer in [('backend/accounts/static/accounts/academic_visual_m40a.js','academic_numeric_r211.js','visual_preview_r182.js'),('mobile/lib/services/academic_visual_m40a.dart','academic_numeric_r211.dart','visual_preview_r182.dart')]:
   s=read(p);self.assertIn(scalar,s);self.assertIn(renderer,s);self.assertNotRegex(s,r'\b(?:fetch|eval|Function|HttpClient|WebView|innerHTML)\s*\(');self.assertIn('strict',s);self.assertIn('verify ',s);self.assertIn('80',s)
 def test_shared_fixture_and_staged_native(self):
  rows=json.loads(read('scripts/fixtures/academic_visual_m40a.json'));self.assertGreaterEqual(len(rows),40);self.assertTrue(any('xunit' in r['q'] for r in rows));self.assertTrue(any(r['q'].startswith('chart:') and r['status']=='ok' for r in rows));self.assertIn('academic_visual_m40a.json',read('mobile/test/m40a_visual_test.dart'))
if __name__=='__main__':unittest.main()
