import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_autopilot_m02.dart';

void main(){
  final now=DateTime(2026,12,7,9);
  Map<String,dynamic> q({String id='q1',bool allowed=true})=>{'id':id,'course_id':'c1','course_code':'MTH','course_name':'Math','topic':'Matrices','question':'What is the order?','options':['A','B','C','D'],'correct_index':1,'source':'Original teacher-authorized practice','explanation':'The second option matches the order.','permission_confirmed':allowed};
  test('schedule respects the remaining day, overlapping lectures and budget',(){
    final result=AcademicAutopilotM02.schedule([{'id':'a'},{'id':'b'},{'id':'c'}],[{'day':1,'start_minute':540,'end_minute':600},{'day':1,'start_minute':570,'end_minute':630}],now,now,60);
    final blocks=result['blocks'] as List;
    expect(blocks.first['start_minute'],630);
    expect(blocks.first['planned_minutes'],45);
    expect(blocks.last['planned_minutes'],15);
    expect(result['scheduled_minutes'],60);
    expect((result['unscheduled'] as List).length,1);
  });
  test('late day does not create impossible study blocks',(){
    final date=DateTime(2026,12,7,22,30);
    final result=AcademicAutopilotM02.schedule([{'id':'a'}],[],date,date,90);
    expect(result['blocks'],isEmpty);expect(result['scheduled_minutes'],0);
  });
  test('catch-up considers most recent evidence and never resurrects missing activities',(){
    final rows=<Map<String,dynamic>>[{'id':'2026-12-07::task::a','priority':50},{'id':'2026-12-07::task::b','priority':98}];
    AcademicAutopilotM02.carryForward(rows,[{'id':'2026-12-06::task::a','done':true},{'id':'2026-12-05::task::a','done':false},{'id':'2026-12-06::task::b','done':false},{'id':'2026-12-06::task::deleted','done':false}]);
    expect(rows.length,2);expect(rows.first['priority'],50);expect(rows.last['priority'],100);expect(rows.last['catch_up'],true);
  });
  test('permission and distinct choices required',(){
    expect(()=>AcademicAutopilotM02.validateQuestion(q(allowed:false)),throwsFormatException);
    expect(()=>AcademicAutopilotM02.validateQuestion({...q(),'options':['A','A','C','D']}),throwsFormatException);
  });
  test('scores preserve reference evidence and count skipped answers incorrect',(){
    final result=AcademicAutopilotM02.score([q(),q(id:'q2')],{'q1':1},'a1',now);
    expect(result['correct'],1);expect(result['total'],2);expect((result['results'] as List).last['correct'],false);
    expect((result['results'] as List).first['source'],q()['source']);
    expect(()=>AcademicAutopilotM02.score([q(),q()],{},'a2',now),throwsArgumentError);
    expect(()=>AcademicAutopilotM02.score([q()],{'outside':1},'a3',now),throwsArgumentError);
  });
  test('mastery distinguishes self-ratings from scored practice; deduplicates and excludes future records',(){
    final attempt=AcademicAutopilotM02.score([q()],{'q1':0},'a1',now);
    final recall={'id':'r1','topic':'Matrices','course_id':'c1','rating':'Hard','created_at':now.toIso8601String()};
    final rows=AcademicAutopilotM02.mastery([recall,recall,{...recall,'id':'r2','created_at':now.add(const Duration(days:1)).toIso8601String()}],[attempt,attempt],now);
    final row=rows.single;expect(row['recall_count'],1);expect(row['scored_count'],1);expect(row['practice_accuracy'],0);expect(row['needs_review'],true);
    final only=AcademicAutopilotM02.mastery([recall],[],now).single;expect(only['practice_accuracy'],isNull);
    expect(AcademicAutopilotM02.mastery([],[],now),isEmpty);
  });
  test('custom availability and commitments are respected',(){
    final plan=AcademicAutopilotM02.schedule([{'id':'a'},{'id':'b'}],[],now,now,60,availableStart:600,availableEnd:720,commitments:[[600,660]]);
    final blocks=plan['blocks'] as List;
    expect(blocks.first['start_minute'],660);
    expect(blocks.last['end_minute'],720);
  });
  test('forecast uses completed unique timed sessions, not future records',(){
    final rows=<Map<String,dynamic>>[for(var i=1;i<=3;i++){'id':'s$i','finished_at':now.subtract(Duration(days:i)).toIso8601String(),'timed_minutes':30}];
    expect(AcademicAutopilotM02.studyForecast([...rows,rows.first,{'id':'future','finished_at':now.add(const Duration(days:1)).toIso8601String(),'timed_minutes':200}],now)?['next_week_at_current_pace'],90);
    expect(AcademicAutopilotM02.studyForecast([rows.first],now),isNull);
  });
  test('adaptive preferred duration, duplicate ID and past day guards',(){
    final plan=AcademicAutopilotM02.schedule([{'id':'a','preferred_minutes':20},{'id':'a','preferred_minutes':20},{'id':'b','preferred_minutes':30}],[],now,now,60,availableStart:600,availableEnd:780);
    final blocks=plan['blocks'] as List;
    expect(blocks.length,2);expect(blocks.first['planned_minutes'],20);expect(blocks.last['planned_minutes'],30);
    expect(()=>AcademicAutopilotM02.schedule([{'id':'a'}],[],now.subtract(const Duration(days:1)),now,60),throwsArgumentError);
  });
}
