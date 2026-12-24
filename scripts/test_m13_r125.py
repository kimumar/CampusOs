"""Portable source-contract checks; actual scheduling behavior is in staged Flutter tests."""
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(p):return (ROOT/p).read_text(encoding='utf-8')
def service(name):return read('mobile/lib/services/'+name+'.dart')
def screen(name):return read('mobile/lib/screens/'+name+'.dart')
class M13R125(unittest.TestCase):
    def test_current_evidence_after_cas(self):
        storage=service('academic_m02_storage'); part=storage.split('static Future<bool> replaceIfCurrent',1)[1].split('static Future<void> write',1)[0]
        self.assertLess(part.index('!guard()'),part.index('jsonEncode(expected)'))
        self.assertLess(part.index('jsonEncode(expected)'),part.index('compute()'))
        self.assertLess(part.index('compute()'),part.index('box.put(key,replacement)'))
        horizon=service('academic_horizon_r103'); self.assertIn('compute:(){',horizon);self.assertIn('==jsonEncode(overrides)',horizon)
    def test_foreground_event_queue_is_local(self):
        s=service('academic_horizon_r103');self.assertIn('AcademicRefreshQueueR95(permitted',s);self.assertIn('!foreground',s);self.assertIn('hasUnlimitedAcademicUsage',s)
        for name in ['AcademicQuotaM24.use','CloudSync','Timer.periodic','http.','AuthApi.brainSync']:
            self.assertNotIn(name,s)
        for name in ['home_screen','academic_coach_m02']:
            self.assertIn('AcademicHorizonR103.request(',screen(name))
        for name in ['courses_screen','lecture_timetable_screen','recall_practice_screen','profile_screen']:
            self.assertIn('AcademicChange056.refresh(',screen(name))
        self.assertIn('AcademicHorizonR103.request(generation)',service('academic_change056'))
    def test_explicit_manual_and_optout(self):
        s=screen('academic_coach_m02');part=s.split('Future<void> _generateHorizon()',1)[1].split('Future<void> _setAutoOutlook',1)[0]
        self.assertLess(part.index("next['scheduled_minutes']==0"),part.index("AcademicQuotaM24.use('autopilot')"))
        self.assertIn('compute:(){',part);self.assertIn('==jsonEncode(availability)',part)
        self.assertIn("'enabled':false",s);self.assertIn('Automatic refresh needs another attempt',s)
    def test_history_and_no_authoritative_completion_write(self):
        s=service('academic_horizon_r103');self.assertIn('StudyMissionStorage.planningHistory(now)',s);self.assertIn('StudySessionStorage.all()',s)
        self.assertIn('HorizonPolicyR125.usedToday',s);self.assertIn('HorizonPolicyR125.candidates',s)
        for name in ['setCompleted','recordFocus','ensureToday','AcademicTaskStorage.save','StudySessionStorage.record']:
            self.assertNotIn(name,s)
        p=service('horizon_policy_r125');self.assertIn('conflicting.contains(id)',p);self.assertIn('horizon_carry_from',p);self.assertIn('Map<String,dynamic>.from(r)',p)
    def test_capacity_deadlines_and_private_schedule(self):
        s=service('academic_brain_r89');self.assertIn('if(available<15)',s);self.assertIn("'unused_minutes':available",s);self.assertIn('dueToday(a)',s)
        self.assertIn('overdue_recovery',service('academic_autopilot_m02'))
        s=screen('brain_sync_r105');self.assertIn('guard:()=>current&&jsonEncode(AcademicM02Storage.cached(AcademicHorizonR103.record,epoch))==jsonEncode(plan)',s)
        self.assertIn("'m02::brain_horizon_plan_r99'",service('manual_backup051'))
        projected=service('saved_plan_metadata_r123');self.assertIn("blocks.add({'start_minute':start,'end_minute':end})",projected)
    def test_date_availability_triggers_refresh_and_ui_listens(self):
        s=screen('academic_coach_m02');part=s.split('Future<void> _saveHorizonOverrides',1)[1].split('Future<void> _generateHorizon',1)[0]
        self.assertIn('AcademicHorizonR103.request(epoch)',part);self.assertIn('horizonPreview=saved',part)
        self.assertIn('changes.addListener(_onHorizonChanged)',s);self.assertIn('changes.removeListener(_onHorizonChanged)',s)
