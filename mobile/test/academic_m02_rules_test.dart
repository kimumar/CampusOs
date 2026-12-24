import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_m02_rules.dart';
void main(){
  test('adaptive review intervals are bounded',(){
    expect(AcademicM02Rules.interval('Again',60),1);
    expect(AcademicM02Rules.interval('Good',4),8);
    expect(AcademicM02Rules.interval('Easy',60),60);
    expect(()=>AcademicM02Rules.interval('unknown',1),throwsArgumentError);
  });
  test('replan preserves completed minutes without crediting unchecked blocks',(){
    final plan=<String,dynamic>{'topics':[{'id':'a','topic':'Dynamics','estimated_minutes':90}], 'schedule':[{'blocks':[{'topic_id':'a','block_key':'a1','minutes':45},{'topic_id':'a','block_key':'a2','minutes':45}]}]};
    expect(AcademicM02Rules.remainingTopics(plan,{'a1'}).single['estimated_minutes'],45);
    expect(AcademicM02Rules.remainingTopics(plan,{'a1','a2'}),isEmpty);
  });
  test('daily activity uses distinct actual records',(){
    final d=DateTime(2026,12,6,12);final at=d.toIso8601String();
    final evidence=AcademicM02Rules.dailyEvidence(AcademicM02Rules.day(d),[{'id':'a','finished_at':at,'timed_minutes':25},{'id':'a','finished_at':at,'timed_minutes':25}], [{'id':'r','created_at':at},{'id':'r','created_at':at}]);
    expect(evidence,{'minutes':25,'recall':1});
  });
  test('rescue evidence must match exact plan generation and block',(){
    final now=DateTime(2026,12,6,12);final at=now.toIso8601String();
    final plan=<String,dynamic>{'schedule':[{'blocks':[{'block_key':'a','minutes':45},{'block_key':'b','minutes':25}]}]};
    Map<String,dynamic> row(String id,String mission,int n,{String? finished})=>{'id':id,'mission_id':mission,'timed_minutes':n,'finished_at':finished??at};
    final sessions=[row('1','m02-rescue::new::a',25),row('1','m02-rescue::new::a',25),row('2','m02-rescue::old::a',45),row('3','ordinary::a',45),row('4','m02-rescue::new::b',25,finished:now.add(const Duration(days:1)).toIso8601String())];
    expect(AcademicM02Rules.timedRescueBlocks(plan,'new',sessions,now),isEmpty);
    sessions.add(row('5','m02-rescue::new::a',20));
    expect(AcademicM02Rules.timedRescueBlocks(plan,'new',sessions,now),{'a'});
  });
  test('partial study credit is bounded and missed blocks use calendar dates',(){
    final plan=<String,dynamic>{'topics':[{'id':'a','topic':'Dynamics','estimated_minutes':90}], 'schedule':[{'date':'2026-12-05','blocks':[{'topic_id':'a','block_key':'a1','minutes':45},{'topic_id':'a','block_key':'a2','minutes':45}]}]};
    expect(AcademicM02Rules.remainingTopics(plan,{'a1'},timedMinutes:{'a1':25,'a2':20}).single['estimated_minutes'],25);
    expect(AcademicM02Rules.missedBlocks(plan,{'a1'},DateTime(2026,12,6)),isTrue);
    expect(AcademicM02Rules.missedBlocks(plan,{'a1','a2'},DateTime(2026,12,6)),isFalse);
  });
}
