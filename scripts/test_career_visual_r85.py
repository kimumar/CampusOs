"""Portable R85 behavior and wiring checks; not Flutter/ORM acceptance."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
def read(path):return (ROOT/path).read_text()
class CareerR85(unittest.TestCase):
    def test_serializer_evidence(self):
        # Exercise actual serializer statements without importing Django or using a live database.
        tree=ast.parse(read('backend/campus_gigs/views.py'))
        fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='serialize')
        body=[x for x in fn.body if not isinstance(x,ast.ImportFrom)]
        fn.body=body
        scope={'PROVIDER':'licensed','CREDIT':'Licensed','PROVIDERS':{'partner':{'name':'Partner'}},'recommendation_reasons':lambda job:[]}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),'serializer','exec'),scope)
        def job(evidence,method='partner'):
            return SimpleNamespace(pk=1,source=SimpleNamespace(access_method=method,name='Source'),verification036=SimpleNamespace(evidence=evidence),title='Role',employer='Employer',description='',arrangement='remote',paid_confirmed=False,compensation='Compensation not disclosed',nigeria_eligible=False,nigeria_eligibility_status='potential',state='',city='',application_url='https://example.org/job',deadline=None,last_verified=None,categories=SimpleNamespace(all=lambda:[]))
        serialize=scope['serialize']
        result=serialize(job({'http_verified':True,'verification_method':'provider_status_api','assessment047':{'dimensions':{'beginner':'experience_not_stated'}}}))
        self.assertTrue(result['provider_status_verified']); self.assertFalse(result['engine_verified']); self.assertEqual(result['experience_status'],'experience_not_stated'); self.assertIn('not specified',result['experience_notice']); self.assertEqual(result['nigeria_eligibility_status'],'potential')
        result=serialize(job({'assessment047':{'dimensions':{'beginner':'excluded'}}})); self.assertFalse(result['provider_status_verified']);self.assertEqual(result['experience_status'],'unconfirmed')
        result=serialize(job(None,'direct')); self.assertFalse(result['engine_verified']);self.assertEqual(result['skill_evidence'],[])
    def test_details_refresh_before_application(self):
        s=read('mobile/lib/screens/campus_gigs_screen.dart').split('class _CampusJobDetailState')[1].split('class CampusCvBuilder')[0]
        self.assertIn('final data = await AuthApi.gigs(_path)',s)
        apply=s.split('Future<void> _apply()')[1].split('Future<void> _report()')[0]
        self.assertLess(apply.index('await _readCurrent()'),apply.index('await launchUrl'));self.assertLess(apply.index('uri != previous'),apply.index('await launchUrl'));self.assertIn('!mounted || !allowed',apply)
        self.assertIn('bottomNavigationBar:',s);self.assertNotIn('FeatureHelpM01',s);self.assertIn('_savedKnown',s);self.assertIn('_trackingKnown',s)
        self.assertIn('AuthApi.remotePolicyChanges',s)
    def test_premium_card_and_filters(self):
        s=read('mobile/lib/screens/campus_gigs_screen.dart');w=read('mobile/lib/widgets/career_visual_r85.dart')
        self.assertIn('return CareerJobCardR85',s);self.assertIn('ExpansionTile(title: const Text(\'Filters\')',s);self.assertIn('_openingJob',s)
        for label in ['Experience not stated','Potentially eligible','Provider status checked','Compensation not disclosed','Sponsored recruitment']:
            self.assertIn(label,w)
        self.assertIn('uri.userInfo.isNotEmpty',w)
    def test_adaptive_reminder_expiry(self):
        s=read('mobile/lib/services/academic_notifications.dart'); k=read('mobile/android/app/src/main/kotlin/com/example/campusos_mobile/ReminderReceiver.kt')
        self.assertIn('if(records.length>before)scheduledBlocks++',s);self.assertNotIn("maps(plan['blocks']).take(3)",s)
        self.assertIn("'expiresMillis': expiry.millisecondsSinceEpoch",s); self.assertIn('entry.optLong("expiresMillis") <= now',k); self.assertIn('expires <= at',k)
