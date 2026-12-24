"""Portable independent forecast fixture arithmetic and static integration checks.
These tests do NOT execute Dart; mobile/test/m11_activity_forecast_r122_test.dart
is the authoritative production-path behavioral suite for native execution.
"""
import unittest
from pathlib import Path
from math import floor
ROOT=Path(__file__).resolve().parents[1]
def read(name): return (ROOT/name).read_text()
def reference(weeks):
    """Independent expected values for the frozen split and native test vectors."""
    test=len(weeks)-4;cal=test-2
    def predict(i,m):
        if m==0:return weeks[i-1]
        if m==1:return sum(weeks[i-3:i])/3
        return (2*weeks[i-1]+weeks[i-2])/3
    def err(m,a,b):return sum(abs(predict(i,m)-weeks[i]) for i in range(a,b))/(b-a)
    method=min(range(3),key=lambda m:err(m,3,cal))
    radius=max(abs(floor(predict(i,method)+.5)-weeks[i]) for i in range(cal,test))
    covered=sum(abs(floor(predict(i,method)+.5)-weeks[i])<=radius for i in range(test,len(weeks)))
    return method,radius,covered,err(method,test,len(weeks)),err(0,test,len(weeks)),floor(predict(len(weeks),method)+.5)
class FixtureMath(unittest.TestCase):
    def test_reference_stable_and_undercoverage(self):
        self.assertEqual(reference([100]*12),(0,0,4,0,0,100))
        self.assertEqual(reference([100]*8+[110,100,110,100])[:3],(0,0,0))
    def test_reference_selected_method_and_independent_calibration(self):
        w=[80,80,60,140,80,160,100,60,120,80,160,140]
        m,r,c,mae,base,point=reference(w)
        self.assertEqual((m,r,c,point),(1,53,3,127));self.assertAlmostEqual(mae,30);self.assertEqual(base,50)
        self.assertEqual(reference(w[:8]+[100]*4)[:2],(m,r))
    def test_reference_baseline_rejection(self):
        m,r,c,mae,base,point=reference([100,100,160,160,80,160,80,160,80,80,160,160])
        self.assertEqual((m,r,c),(1,53,4));self.assertGreater(mae,base)
class Wiring(unittest.TestCase):
    def test_model_and_range_frozen_before_holdout(self):
        s=read('mobile/lib/services/activity_forecast_r101.dart')
        self.assertIn('testStart=n-4, calibrationStart=testStart-2',s)
        self.assertIn('error(candidate,3,calibrationStart)',s)
        self.assertIn('i=calibrationStart;i<testStart;i++',s)
        self.assertIn('i=testStart;i<n;i++',s)
        self.assertLess(s.index('if(drift)return'),s.index("'forecast_minutes':point"))
        self.assertLess(s.index('if(mae>baseline'),s.index("'forecast_minutes':point"))
        self.assertLess(s.index('if(covered<3)'),s.index("'forecast_minutes':point"))
    def test_history_boundary_invalid_evidence_and_cache(self):
        s=read('mobile/lib/services/academic_autopilot_m02.dart')
        for term in ['oldest~/7','daily.removeWhere','minutes>1440','conflicted.contains','historyDays!=null','s[\'deleted\']','s[\'is_deleted\']','s[\'archived\']','date.isBefore(cutoff)','!date.isBefore(today)']:
            self.assertIn(term,s)
        self.assertIn('StudySessionStorage.all()',read('mobile/lib/screens/academic_coach_m02.dart'))
        self.assertIn('AccountScope.owns(key)',read('mobile/lib/services/study_session_storage.dart'))
    def test_shared_consumers_no_plus_28_day_cap(self):
        s=read('mobile/lib/screens/academic_report_screen.dart')
        self.assertNotIn('hasUnlimitedAcademicUsage?28:',s)
        self.assertIn('ActivityForecastR101.explanation(forecast)',s)
        self.assertIn('historyDays:AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance',s)
        for path in ['screens/academic_coach_m02.dart','services/academic_assistant_r90.dart','services/academic_insights_r88.dart']:
            self.assertIn('activity_forecast_explanation',read('mobile/lib/'+path))
        self.assertIn('historyDays:historyDays',read('mobile/lib/services/academic_insights_r88.dart'))
        self.assertIn('AcademicBrainR89.memory(',read('mobile/lib/screens/academic_assistant_r90.dart'))
    def test_local_only_and_grade_guard(self):
        s=read('mobile/lib/services/activity_forecast_r101.dart')
        for term in ['http://','https://','Hive','AuthApi','dart:io','write(']:self.assertNotIn(term,s)
        s=read('mobile/lib/services/academic_assistant_r90.dart')
        self.assertLess(s.index('cgpa|gpa|grade|grades|pass|fail'),s.index('forecast|prediction|predict|outlook|momentum'))
