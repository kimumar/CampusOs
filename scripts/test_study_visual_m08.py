"""Static visual integration contracts, not Flutter runtime results."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]

def read(name):
    return (ROOT/name).read_text(encoding='utf-8')

class StudyVisualContracts(unittest.TestCase):
    def test_all_five_screens_use_scoped_components(self):
        for name in ('academic_coach_m02','academic_intelligence_m02','growth_m03_screen','server_growth_m03_screen','institutional_questions_m02'):
            text=read(f'mobile/lib/screens/{name}.dart')
            for token in ('StudyPageM08','StudyHeroM08','StudyPanelM08','StudyProgressM08','StudyAccessM08','FeatureHelpM01'):
                self.assertIn(token,text,(name,token))
    def test_component_is_presentation_only(self):
        text=read('mobile/lib/widgets/study_visual_m08.dart')
        self.assertEqual(text.count('import '),1)
        self.assertIn("import 'package:flutter/material.dart';",text)
        for token in ('AuthApi','http.','SharedPreferences','Future<','Reward','Navigator.'):
            self.assertNotIn(token,text)
    def test_access_and_actions_preserved(self):
        for name,tokens in {
            'academic_coach_m02':('!permitted?','_run(_saveBudget)','_run(_submit)','if(permitted)setState'),
            'academic_intelligence_m02':('!accessible?','_run(_generate)','_run(_replan)','_run(()=>_studyBlock(b))'),
            'growth_m03_screen':('!allowed?','_run(()=>_start(id))','_run(_shareTimetable)','No cash or Plus grant is issued'),
            'server_growth_m03_screen':('!allowed?',"'action':'enroll'","'action':'finish_focus'","'action':'consent'"),
            'institutional_questions_m02':('!allowed?','_run(_submit)','_run(()=>_load(next!))','RadioGroup<int>'),
        }.items():
            text=read(f'mobile/lib/screens/{name}.dart')
            for token in tokens:
                self.assertIn(token,text,(name,token))
    def test_widget_acceptance_prepared(self):
        text=read('mobile/test/study_visual_m08_test.dart')
        for token in ('Brightness.values','Size(320, 640)','TextScaler.linear(2)','tester.takeException()','No target yet','Disabled answer'):
            self.assertIn(token,text)
