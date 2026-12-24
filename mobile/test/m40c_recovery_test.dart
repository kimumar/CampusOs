import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_insights_r88.dart';
import 'package:campusos_mobile/services/academic_assistant_r90.dart';
void main(){
  final now=DateTime.utc(2026,12,13,12);
  Map<String,dynamic> attempt(String id,int days,int count)=>{'id':id,'created_at':now.subtract(Duration(days:days)).toIso8601String(),'total':3,'correct':count,'results':[for(var i=0;i<3;i++){'course_id':'c1','topic':'Mechanics','question_id':'q$i','question':'Question $i','options':['a','b','c','d'],'correct_index':0,'chosen_index':i<count?0:1,'correct':i<count}]};
  test('matched recent evidence is bounded and scoped',(){
    final rows=[attempt('a',10,3),attempt('b',2,1),attempt('old',20,0)];
    expect(AcademicInsightsR88.recoveryComparisons(rows,{'c1'},now,14)['c1'],{'pairs':3,'earlier_correct':3,'recent_correct':1});
    expect(AcademicInsightsR88.recoveryComparisons(rows,{'c1'},now,7),isEmpty);
    expect(AcademicInsightsR88.recoveryComparisons(rows,{'c2'},now,14),isEmpty);
  });
  test('recovery is advisory, stale evidence refused',(){
    final memory=<String,dynamic>{'as_of':now.toIso8601String(),'courses':[{'course_id':'c1','course_code':'PHY101','course_name':'Physics','priority':76,'reasons':['Recorded unresolved difficulty']}],'topics':[{'course_id':'c1','topic':'Mechanics','weak':true}]};
    final message=AcademicAssistantR90.recoveryReview('Review my academic recovery',memory,{'c1':{'pairs':3,'earlier_correct':3,'recent_correct':1}},now,14);
    expect(message,contains('performance declined'));expect(message,contains('Not official grades'));expect(message,contains('Nothing was changed.'));
    expect(AcademicAssistantR90.recoveryReview('Review my academic recovery',memory,{},now.add(const Duration(minutes:6)),14),contains('stale'));
  });
}
