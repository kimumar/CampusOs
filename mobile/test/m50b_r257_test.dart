import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
import 'package:campusos_mobile/services/academic_insights_r88.dart';
import 'package:campusos_mobile/services/academic_assistant_r90.dart';
void main(){
  test('R257 explicit relations and date evidence',(){
    const text='Published: 2020-01-01\nMomentum variables: mass, velocity.\nMomentum prerequisites: vector algebra.';
    final index=AcademicDocumentIndexR214.build(text),hit=AcademicDocumentIndexR214.search(text,AcademicDocumentIndexR214.build(text),'momentum').first;
    expect(AcademicDocumentIndexR214.answerStatements(text,index,hit,'Momentum','variables').single['text'],'Momentum variables: mass, velocity.');
    expect(AcademicDocumentIndexR214.labelledDate(text,DateTime.utc(2026))?['value'],'2020-01-01');
    expect(AcademicDocumentIndexR214.labelledDate('Published: 2020-02-31',DateTime.utc(2026)),isNull);
    expect(LogicalRouteM50A.plan('compare recovery today for 60 minutes from 18:00 to 20:00',null)?.single['strategy_compare'],true);
  });
  test('R257 independently checked formula and optional expression',(){
    final row={'correct':false,'question':'select the expression equivalent to x+x','options':['2x','x','3x','4x'],'correct_index':0,'chosen_index':1};
    expect(AcademicInsightsR88.recordedDiscrepancy(row),'formula_option');
    final worked={...row,'question':'calculate x*2 where x=3','options':['6','9','3','12'],'worked_expression':'x*3'};
    expect(AcademicInsightsR88.recordedDiscrepancy(worked),'recorded_expression');
    expect(AcademicInsightsR88.recordedDiscrepancy({...worked,'worked_expression':'x*2'}),'recorded_evaluation');
    expect(AcademicInsightsR88.recordedDiscrepancy({...worked,'worked_expression':'x*3 where x=9'}),isNull);
  });
  test('R257 matched completed trial requires comparable content and scope',(){
    final start=DateTime.utc(2026,12,7),now=start.add(const Duration(days:7));
    Map<String,dynamic> attempt(String id,DateTime at,bool correct)=>{'id':id,'created_at':at.toIso8601String(),'total':3,'correct':correct?3:0,'results':List.generate(3,(i)=>{'question_id':'q$i','course_id':'c1','topic':'Physics','question':'Question $i','options':['a','b','c','d'],'correct_index':0,'chosen_index':correct?0:1,'correct':correct})};
    final rows=[attempt('a',start.subtract(const Duration(days:2)),false),attempt('b',start.add(const Duration(days:2)),true)];
    final trial={'id':'trial','course_id':'c1','minutes':25,'routine':'practice','status':'helpful','created_at':start.toIso8601String(),'feedback_at':now.toIso8601String(),'baseline_days':7,'observation_complete':true};
    expect(AcademicAssistantR90.matchedTrials({'entries':[trial]},'c1',rows,now,14).single['recent_correct'],3);
    expect(AcademicAssistantR90.matchedTrials({'entries':[trial,{...trial,'id':'second'}]},'c1',rows,now,14),isEmpty);
    expect(AcademicAssistantR90.matchedTrials({'entries':[trial]},'c1',rows,now,7),isEmpty);
  });
}
