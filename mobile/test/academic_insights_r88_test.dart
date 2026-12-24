import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_insights_r88.dart';
import 'package:campusos_mobile/services/academic_autopilot_m02.dart';
import 'package:campusos_mobile/services/academic_m02_rules.dart';
import 'package:campusos_mobile/services/revision_m02.dart';

void main(){
  final now=DateTime(2026,12,9,10);
  String ago(int days)=>now.subtract(Duration(days:days)).toIso8601String();
  Map<String,dynamic> recall(String id,String question,String rating,int days)=>{'id':id,'course_id':'a','topic':'Algebra','question':question,'rating':rating,'created_at':ago(days)};
  Map<String,dynamic> attempt(String id,String course,bool correct,int days)=>{'id':id,'created_at':ago(days),'results':[{'question_id':'q','course_id':course,'topic':'Algebra','correct':correct}]};
  test('unknown course evidence stays unknown, deadlines outweigh activity',(){
    final rows=AcademicInsightsR88.courses(courses:[{'id':'a','code':'MTH'},{'id':'b','code':'PHY'}],tasks:[{'id':'t','course_id':'b','kind':'assignment','due_at':now.add(const Duration(hours:4)).toIso8601String()}],sessions:[],recall:[],attempts:[],bank:{},now:now,historyDays:null);
    expect(rows.first['course_id'],'b');expect(rows.first['status'],'Deadline attention');expect(rows.last['status'],'Evidence limited');expect(rows.last['unique_questions'],0);
  });
  test('one easy recall does not clear a different hard question',(){
    final evidence=AcademicInsightsR88.topicEvidence([recall('a','First','Hard',3),recall('b','Second','Easy',1)],[],{},now,historyDays:14);
    expect(evidence.single['needs_review'],true);
  });
  test('valid bank rating supersedes old self-rating, future rating cannot',(){
    final row=recall('a','Question','Hard',4);
    final bank={'a':{'rating':'Good','reviewed_at':ago(1)}};
    expect(AcademicInsightsR88.topicEvidence([row],[],bank,now,historyDays:14).single['needs_review'],false);
    expect(AcademicInsightsR88.topicEvidence([row],[],{'a':{'rating':'Good','reviewed_at':ago(-1)}},now,historyDays:14).single['needs_review'],true);
    expect(AcademicInsightsR88.topicEvidence([row],[],bank,now,historyDays:2),isEmpty);
  });
  test('repeated practice is not distinct question evidence',(){
    final rows=AcademicInsightsR88.topicEvidence([], [attempt('x','a',false,3),attempt('y','a',true,2),attempt('z','a',true,1)],{},now,historyDays:null);
    expect(rows.single['scored_count'],3);expect(rows.single['unique_questions'],1);expect(rows.single['latest_question_accuracy'],100);expect(rows.single['needs_review'],false);
  });
  test('revision identity includes course and ties favor unresolved mistakes',(){
    final due=RevisionM02.dueItems([], [attempt('x','a',false,4),attempt('y','b',true,4),attempt('z','a',true,4)],{},now);
    expect(due.single['course_id'],'a');expect(due.single['difficult'],true);
  });
  test('conflicting duplicates and future activity are rejected',(){
    final row={'id':'s','finished_at':ago(1),'timed_minutes':40};
    expect(AcademicInsightsR88.timed([row,row],now,now.subtract(const Duration(days:7))).length,1);
    expect(AcademicInsightsR88.timed([row,{...row,'timed_minutes':50},{...row,'id':'future','finished_at':ago(-1)}],now,now.subtract(const Duration(days:7))),isEmpty);
  });
  test('course coaching does not override deadline priority',(){
    final rows=<Map<String,dynamic>>[{'course_id':'a','kind':'task','priority':95},{'course_id':'a','kind':'study','priority':83}];
    AcademicInsightsR88.enrich(rows,[{'course_id':'a','priority':95,'next_action':'Deadline'}]);
    expect(rows.first['priority'],95);expect(rows.last['priority'],89);
  });
  test('plan cannot reserve past exam time, overdue assignments remain recoverable',(){
    final rows=<Map<String,dynamic>>[{'id':'exam','task_kind':'exam','deadline_at':now.add(const Duration(minutes:30)).toIso8601String()},{'id':'late','task_kind':'assignment','deadline_at':ago(1)}];
    final plan=AcademicAutopilotM02.schedule(rows,[],now,now,90);
    final blocks=plan['blocks'] as List;
    expect(blocks.first['end_minute'],630);expect(blocks.last['id'],'late');
    final next=AcademicAutopilotM02.schedule(rows,[],now.add(const Duration(days:1)),now,90);
    expect((next['blocks'] as List).map((x)=>x['id']),['late']);
  });
  test('changed or duplicate examination cannot authorize stale recovery',(){
    final topic={'id':'a','course_code':'MTH','exam_date':'2026-12-10'};
    final exam={'id':'e','course_code':'MTH','kind':'exam','due_at':now.add(const Duration(days:1)).toIso8601String()};
    expect(AcademicM02Rules.rescueCurrent([topic],[exam],{'a':'e'},now),true);
    expect(AcademicM02Rules.rescueCurrent([topic],[{...exam,'due_at':now.add(const Duration(days:2)).toIso8601String()}],{'a':'e'},now),false);
    expect(AcademicM02Rules.rescueCurrent([topic],[exam,{...exam,'id':'e2'}],{},now),false);
  });
}
