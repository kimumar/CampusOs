import ast, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def src(p):return (ROOT/p).read_text()
class M41B(unittest.TestCase):
 def test_retired_endpoint(self):
  tree=ast.parse(src('backend/campus_pulse/views.py'));f=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='community_pulse');f.decorator_list=[]
  class Response(dict):
   def __init__(self,data,status):super().__init__(data);self.status=status
  ns={'JsonResponse':Response};exec(compile(ast.Module(body=[f],type_ignores=[]),'pulse','exec'),ns);r=ns['community_pulse'](None,'weekly');self.assertEqual(r.status,410);self.assertEqual(r['Cache-Control'],'private, no-store');self.assertIn("if(feature=='pulse')return false",src('mobile/lib/services/auth_api.dart'))
 def test_shared_projection_and_privacy(self):
  for p in ['mobile/lib/screens/academic_report_screen.dart','mobile/lib/screens/campus_ai_r161.dart']:self.assertIn('AcademicInsightsR88.weeklyEvidence',src(p))
  s=src('backend/accounts/static/accounts/revision_r146.js');self.assertIn('official_grades_available:false',s);self.assertIn('CWForecastR150.authorize(owner)',s);self.assertIn('conflicts.has(k)',s)
 def test_independent_class_defaults_and_optin(self):
  s=src('mobile/lib/services/academic_reminder_policy_r183.dart');self.assertIn("'class': [60, 15]",s);self.assertIn("optedIn&&kind=='exam'&&lead>0&&lead<=120",s)
 def test_native_history_source_wiring(self):
  s=src('mobile/android/app/src/main/kotlin/com/example/campusos_mobile/ReminderReceiver.kt');self.assertIn('AndroidKeyStore',s);self.assertIn('AES/GCM/NoPadding',s);self.assertIn('entry.optLong("expiresMillis") <= now',s);self.assertIn('!critical && inQuiet(entry)',s);self.assertIn('remember(context,entry,posted,now)',s);self.assertIn('obj.optString("owner") != owner',s);self.assertIn('VISIBILITY_PRIVATE',s)
 def test_history_consumer(self):
  s=src('mobile/lib/screens/local_inbox053_screen.dart');self.assertIn('AcademicNotifications',s);self.assertIn('delivered',s)
