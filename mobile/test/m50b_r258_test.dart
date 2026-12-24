import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/revision_m02.dart';
import 'package:campusos_mobile/services/backup_merge_r124.dart';
import 'package:campusos_mobile/services/academic_assistant_r90.dart';
void main(){
  test('R258 practice correction preserves original scoring and additive backup',(){
    final now=DateTime.utc(2026,12,14);
    final attempt={'id':'a','created_at':now.subtract(const Duration(days:1)).toIso8601String(),'total':1,'correct':1,'results':[{'course_id':'c','question_id':'q','topic':'test','options':['a','b','c','d'],'chosen_index':0,'correct_index':0,'correct':true}]};
    final practice=<String,dynamic>{'attempts':[attempt]};
    final corrected=RevisionM02.setAdaptive(practice,'a',true,now,14,{'c'});
    expect(RevisionM02.adaptiveAttempts(corrected),isEmpty);
    expect(RevisionM02.attempts(corrected).single['correct'],1);
    expect(RevisionM02.adaptiveRows(corrected,now,14,{'c'}).single['excluded'],true);
    expect(RevisionM02.adaptiveRows(corrected,now,14,{'other'}),isEmpty);
    final merged=BackupMergeR124.propose('campus_academic_m02_v1','m02::practice',corrected,practice,now);
    expect(merged,isNotNull);
    expect((merged!.value as Map)['adaptive_exclusions'],['a']);
    expect(RevisionM02.adaptiveAttempts(RevisionM02.setAdaptive(corrected,null,false,now,14,{'c'})).length,1);
  });
  test('R258 strategy selection requires repeated positive comparable outcomes',(){
    final trial={'routine':'practice','pairs':4,'earlier_correct':1,'recent_correct':3};
    expect(AcademicAssistantR90.scoredRoutine([trial]),isNull);
    expect(AcademicAssistantR90.scoredRoutine([trial,trial]),'practice');
    expect(AcademicAssistantR90.scoredRoutine([trial,{...trial,'recent_correct':0}]),isNull);
  });
}
