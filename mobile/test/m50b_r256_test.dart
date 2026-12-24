import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
import 'package:campusos_mobile/services/academic_insights_r88.dart';
void main(){
  test('bounded M50B device routes',(){
    for(final q in ['define momentum from my documents','compare study tomorrow for 30 vs 60 minutes from 18:00 to 20:00','compare cgpa targets 3.5 vs 4.0 from 3.0 with 60 prior credits on 5 point scale']){expect(LogicalRouteM50A.plan(q,null),isNotNull,reason:q);}
  });
  test('explicit exact document statement and changed source rejection',(){
    const text='Momentum is mass times velocity. Momentum is conserved in an isolated system.';
    final index=AcademicDocumentIndexR214.build(text);
    final hit=AcademicDocumentIndexR214.search(text,index,'momentum').first;
    final rows=AcademicDocumentIndexR214.answerStatements(text,index,hit,'momentum','define');
    expect(rows.first['text'],'Momentum is mass times velocity.');
    expect(AcademicDocumentIndexR214.answerStatements('Changed',index,hit,'momentum','define'),isEmpty);
  });
  test('numeric discrepancy is not a causal diagnosis',(){
    final row={'correct':false,'question':'calculate 2+3','options':['5','6','7','8'],'correct_index':0,'chosen_index':1};
    expect(AcademicInsightsR88.recordedDiscrepancy(row),'arithmetic_value');
    expect(AcademicInsightsR88.recordedDiscrepancy({...row,'correct_index':2}),isNull);
  });
}
