import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_assistant_r90.dart';
import 'package:campusos_mobile/services/academic_brain_r89.dart';
import 'package:campusos_mobile/services/academic_insights_r88.dart';
import 'package:campusos_mobile/services/revision_m02.dart';
import 'package:campusos_mobile/services/academic_m02_rules.dart';
void main(){
  final now=DateTime.utc(2026,12,10,12);
  final memory=<String,dynamic>{'courses':[{'course_id':'a','course_code':'MEE 401','course_name':'Thermodynamics','nearest_deadline':now.add(const Duration(days:2)).toIso8601String(),'next_action':'Revise'},{'course_id':'b','course_code':'MEE 403','course_name':'Fluid Mechanics','nearest_deadline':now.add(const Duration(days:3)).toIso8601String(),'next_action':'Practice'}],'topics':[]};
  test('named follow-up inherits intent but not previous course',(){
    final first=AcademicAssistantR90.answer('What is my deadline in MEE 401?',memory);
    final second=AcademicAssistantR90.answer('What about MEE 403?',memory,previousCourse:'a',previousQuestion:first['context_question'] as String);
    expect(second['route'],'planner');expect(second['course_id'],'b');expect(second['message'],contains('Fluid Mechanics'));
  });
  test('bare follow-up keeps course and intent; unknown and stale context clarify',(){
    final r=AcademicAssistantR90.answer('Tell me more',memory,previousCourse:'a',previousQuestion:'deadline');expect(r['course_id'],'a');expect(r['route'],'planner');
    expect(AcademicAssistantR90.answer('What about MEE 999?',memory,previousCourse:'a',previousQuestion:'deadline')['route'],'');
    expect(AcademicAssistantR90.answer('Tell me more',memory,previousCourse:'missing',previousQuestion:'deadline')['route'],'');
    expect(AcademicAssistantR90.answer('What about MEE 403?',memory,previousCourse:'missing',previousQuestion:'deadline')['course_id'],'b');
  });
  test('saved advisory schedule only exposes current day and active course blocks',(){
    final plan={'days':[{'date':AcademicM02Rules.day(now),'blocks':[{'course_id':'a'},{'course_id':'b'},{'course_id':'deleted'}]}]};
    expect(AcademicAssistantR90.answer('Show saved schedule',memory,savedPlan:plan,now:now)['message'],contains('2 suggested blocks'));
    expect(AcademicAssistantR90.answer('Show saved schedule',memory,savedPlan:plan,now:now,selectedCourse:'a')['message'],contains('1 suggested blocks'));
    expect(AcademicAssistantR90.answer('Show saved schedule',memory,savedPlan:plan,now:now.add(const Duration(days:1)))['message'],contains('earlier day'));
  });
  test('feedback enrichment is a derived snapshot',(){
    final result=AcademicAssistantR90.withFeedback(memory,{},now,14);expect(result,equals(memory));expect(identical(result,memory),isFalse);
  });
  test('newer direct recall overrides old bank and newer bank overrides direct',(){
    final row=<String,dynamic>{'id':'r','course_id':'a','topic':'Entropy','question':'q','created_at':now.subtract(const Duration(days:3)).toIso8601String(),'reviewed_at':now.subtract(const Duration(days:1)).toIso8601String(),'rating':'Good','next_review_at':now.add(const Duration(days:2)).toIso8601String()};
    final old={'r':{'reviewed_at':now.subtract(const Duration(days:2)).toIso8601String(),'rating':'Again','due':now.toIso8601String()}};
    expect(RevisionM02.effectiveRecall(row,old,now)['rating'],'Good');expect(AcademicInsightsR88.topicEvidence([row],[],old,now,historyDays:null).single['hard_count'],0);
    final newer={'r':{'reviewed_at':now.toIso8601String(),'rating':'Again','due':now.toIso8601String()}};
    expect(RevisionM02.effectiveRecall(row,newer,now)['rating'],'Again');expect(RevisionM02.dueItems([row],[],newer,now).single['difficult'],true);expect(row['rating'],'Good');
  });
  test('archived duplicate course identity excludes advisory evidence',(){
    expect(AcademicBrainR89.activeCourseIds([{'id':'a'},{'id':'a','is_deleted':true},{'id':'b'}]),{'b'});
  });
}
