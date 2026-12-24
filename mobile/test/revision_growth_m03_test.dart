import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/revision_m02.dart';
import 'package:campusos_mobile/services/growth_m03.dart';
void main(){
  test('shared evidence contains no question text or answer key',(){
    final row=RevisionM02.compactShared({'total':1,'results':[{'id':5,'course_id':1,'course_code':'MTH','topic':'Algebra','correct':false,'question':'private content','correct_index':1}]},{1:'local'},DateTime(2026,12,6));
    final result=(row['results'] as List).first as Map;expect(result['question_id'],'institutional:5');expect(result.containsKey('question'),false);expect(result.containsKey('correct_index'),false);
  });
  test('challenge day and expiry use Lagos midnight regardless of device zone',(){
    final start=DateTime(2026,12,2);
    expect(GrowthM03.progress('consistency',start,DateTime.utc(2026,12,8,22,59),[],[])['ended'],0);
    expect(GrowthM03.progress('consistency',start,DateTime.utc(2026,12,8,23),[],[])['ended'],1);
    expect(GrowthM03.lagosDay(DateTime.utc(2026,12,8,23)),'2026-12-09');
  });
  test('future dated activity does not count toward challenge',(){
    final p=GrowthM03.progress('consistency',DateTime(2026,12,1),DateTime(2026,12,1,12),[{'id':'a','finished_at':'2026-12-01T13:00:00','timed_minutes':60}],[]);expect(p['value'],0);
  });
  test('duplicate timed session counts only once',(){
    final row={'id':'a','finished_at':'2026-12-01T10:00:00','timed_minutes':25};final p=GrowthM03.progress('hours',DateTime(2026,12,1),DateTime(2026,12,1,12),[row,row],[]);expect(p['value'],25);
  });
  test('later correct scored evidence supersedes an older mistake for due queue',(){
    final row={'question_id':'a','topic':'Algebra','course_id':'local'};
    final attempts=[{'created_at':'2026-12-01T10:00:00','results':[{...row,'correct':false}]},{'created_at':'2026-12-02T10:00:00','results':[{...row,'correct':true}]}];
    expect(RevisionM02.dueTopics([],attempts,{},DateTime(2026,12,6)),isEmpty);
  });
  test('a correct question never clears another question in the same topic',(){
    final a={'question_id':'a','course_id':'c','topic':'Algebra','correct':false};
    final b={'question_id':'b','course_id':'c','topic':'Algebra','correct':true};
    final rows=[{'created_at':'2026-12-01T10:00:00','results':[a]},{'created_at':'2026-12-02T10:00:00','results':[b]}];
    final now=DateTime(2026,12,10);
    expect(RevisionM02.dueItems([],rows,{},now).map((r)=>r['question_id']),['a']);
    expect(RevisionM02.dueItems([],rows,{},now,includeMaintenance:true).map((r)=>r['question_id']),['a','b']);
  });
}
