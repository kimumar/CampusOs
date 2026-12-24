import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_retention_r99.dart';
void main(){
  test('course and question compound identity prevents cross-course collision',(){expect(AcademicRetentionR99.identity({'course_id':'a','question_id':'same'}),isNot(AcademicRetentionR99.identity({'course_id':'b','question_id':'same'})));expect(AcademicRetentionR99.identity({'course_id':'a','question_id':'same'}),AcademicRetentionR99.identity({'course_id':'a','question_id':'same'}));});
  test('sparse evidence preserves schedule',(){final model=AcademicRetentionR99.fit([],DateTime.utc(2026,12,10));expect(model['validated'],false);expect(AcademicRetentionR99.interval(model,7),7);});
  test('same-time duplicates cannot manufacture repeated evidence',(){final at=DateTime.utc(2026,12,1).toIso8601String();final result={'question_id':'one','course_id':'a','topic':'test','correct':true};final model=AcademicRetentionR99.fit(List.generate(100,(_)=>{'created_at':at,'results':[result]}),DateTime.utc(2026,12,10));expect(model['repeat_observations'],0);expect(model['validated'],false);});
  test('validated estimates may shorten but never extend intervals',(){final model={'validated':true,'probabilities':<double>[0.9,0.5,0.3,0.1],'training_counts':<int>[10,10,10,10]};expect(AcademicRetentionR99.interval(model,7),1);expect(AcademicRetentionR99.interval(model,1),1);});
}
