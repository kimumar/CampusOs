"""Portable source-wiring checks; Dart behavior requires the staged native fixtures."""
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def src(name,kind='services'):return (ROOT/'mobile/lib'/kind/(name+'.dart')).read_text()
class M14R126(unittest.TestCase):
    def test_shared_preference_enrichment(self):
        for name in ('academic_assistant_r90','academic_coach_m02','academic_report_screen'):
            self.assertIn('AcademicAssistantR90.withFeedback',src(name,'screens'))
        self.assertIn('AcademicAssistantR90.enrich',src('study_mission_storage'))
    def test_refresh_after_authoritative_edits(self):
        for name in ('academic_assistant_r90','academic_coach_m02','recall_history_screen','recall_practice_screen','circle_focus054'):
            self.assertIn('AcademicChange056.refresh(',src(name,'screens'))
        coordinator=src('academic_change056');self.assertIn('AcademicHorizonR103.request(generation)',coordinator);self.assertIn('&& syncCloud) CloudSync.queueSync()',coordinator)
    def test_scoped_navigation(self):
        screen=src('academic_assistant_r90','screens');self.assertIn('AcademicPlannerScreen(initialCourseId:target)',screen);self.assertIn('AcademicCoachM02(initialTab:1,initialCourseId:target)',screen);self.assertIn('priorDays!=days',screen)
        self.assertIn('previousQuestion:rememberSession?previousQuery:null',screen);self.assertIn('transcript.length>10',screen)
    def test_shared_review_projection(self):
        for name,kind in [('academic_insights_r88','services'),('recall_history_screen','screens')]:self.assertIn('RevisionM02.effectiveRecall(',src(name,kind))
        self.assertIn('reviewed_at',src('recall_storage'));self.assertIn('final effective=effectiveRecall(',src('revision_m02'))
    def test_course_history_vs_current_advice(self):
        brain=src('academic_brain_r89');self.assertIn('!deletedIds.contains',brain);self.assertIn('live(r)&&ids.contains',brain)
        self.assertIn('activeCourseIds(courseRecords)',src('academic_report_screen','screens'))
        mission=src('study_mission_storage');self.assertIn('courseById.containsKey',mission);self.assertIn('old.where((m) => m[\'version\'] == 2 && m[\'done\'] == true)',mission)
    def test_no_new_sync_boundary(self):
        self.assertIn('syncCloud:false',src('academic_assistant_r90','screens'))
        self.assertIn('consent!=true',src('academic_assistant_r90','screens'))
        self.assertNotIn('CloudSync',src('academic_assistant_r90'))
if __name__=='__main__':unittest.main()
