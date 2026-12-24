import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_insights_r88.dart';
import 'package:campusos_mobile/services/academic_reminder_policy_r183.dart';
void main(){
 test('weekly recorded evidence excludes unauthorized and deleted rows',(){
  final now=DateTime(2026,12,12,12);
  Map<String,dynamic> row(String id,int d,{String course='c1',bool deleted=false,int m=20})=>{'id':id,'finished_at':DateTime(2026,12,d,8).toIso8601String(),'course_id':course,'timed_minutes':m,'deleted':deleted};
  final sessions=[row('a',12),row('b',11),row('c',10),row('deleted',9,deleted:true),row('foreign',9,course:'c2'),row('future',13),row('untimed',8,m:0)];
  Map<String,dynamic> run(int days)=>AcademicInsightsR88.weeklyEvidence(sessions:sessions,recall:[],attempts:[],tasks:[],active:{'c1'},now:now,historyDays:days);
  final result=run(7);expect(result['sessions'],3);expect(result['minutes'],60);expect(result['streak'],3);expect(result['scored'],0);expect(result['official_grades_available'],false);expect(result['achievements'],['Recorded timed study on 3 days']);expect(run(0)['minutes'],0);
 });
 test('priority exception opt-in and bounded exam only',(){expect(AcademicReminderPolicyR183.criticalException('exam',120,true),true);expect(AcademicReminderPolicyR183.criticalException('exam',121,true),false);expect(AcademicReminderPolicyR183.criticalException('exam',15,false),false);expect(AcademicReminderPolicyR183.criticalException('class',15,true),false);});
}
