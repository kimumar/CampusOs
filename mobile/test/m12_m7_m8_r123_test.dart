import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_retention_r99.dart';
import 'package:campusos_mobile/services/revision_m02.dart';
import 'package:campusos_mobile/services/intervention_learning_r101.dart';
import 'package:campusos_mobile/services/private_recovery_r123.dart';
import 'package:campusos_mobile/services/saved_plan_metadata_r123.dart';
import 'package:campusos_mobile/services/bounded_image_r123.dart';

void main(){
  final now=DateTime.utc(2026,12,10);
  Map<String,dynamic> attempt(String id,DateTime at,List<Map<String,dynamic>> results)=>{'id':id,'created_at':at.toIso8601String(),'results':results};
  Map<String,dynamic> score(String course,String question,bool correct)=>{'course_id':course,'question_id':question,'correct':correct,'topic':'Topic'};
  test('distinct chronological repeat evidence validates only a supported course curve',(){
    var at=now.subtract(const Duration(days:40));final rows=<Map<String,dynamic>>[];
    for(var i=0;i<13;i++){if(i>0)at=at.add(Duration(days:i.isOdd?1:4));rows.add(attempt('$i',at,[for(var q=0;q<5;q++)score('a','$q',i.isOdd)]));}
    final model=AcademicRetentionR99.fit(rows,now,course:'a');
    expect(model['validated'],true);expect(model['brier'],lessThan(model['baseline_brier']));expect(AcademicRetentionR99.interval(model,4),lessThan(4));
    expect(AcademicRetentionR99.fit(rows,now,course:'b')['validated'],false);
  });
  test('conflicting replay and cross course identity never manufacture repeat observations',(){
    final a=attempt('x',now.subtract(const Duration(days:2)),[score('a','1',true)]);
    final b=attempt('x',now.subtract(const Duration(days:1)),[score('a','1',false)]);
    final rows=AcademicRetentionR99.observations([a,b,attempt('y',now,[score('b','1',true)])],now);
    expect(rows.length,1);expect(rows.single['course_id'],'b');
  });
  test('same question and instant with contradictory score is excluded',(){
    expect(AcademicRetentionR99.observations([attempt('a',now,[score('a','q',true)]),attempt('b',now,[score('a','q',false)])],now),isEmpty);
  });
  test('authorized institutional page adapts mapped course only, with unchanged IDs',(){
    final page=<Map<String,dynamic>>[{'id':3},{'id':2},{'id':1}];
    final rows=[attempt('a',now.subtract(const Duration(days:10)),[score('a','institutional:1',false),score('a','institutional:2',true)])];
    expect(RevisionM02.institutionalOrder(page,rows,'a',now,14).map((r)=>r['id']),[1,2,3]);
    expect(RevisionM02.institutionalOrder(page,rows,'b',now,14),page);
    expect(RevisionM02.institutionalOrder(page,rows,'a',now,1),page);
  });
  Map<String,dynamic> trial(int i,{String status='helpful',String routine='retrieval'}){final start=now.subtract(Duration(days:40-i*5));return {'id':'$i','course_id':'a','routine':routine,'minutes':25,'created_at':start.toIso8601String(),'feedback_at':start.add(const Duration(days:2)).toIso8601String(),'baseline_days':2,'baseline_minutes':20,'observed_minutes':40,'baseline_actions':1,'observed_actions':5,'observation_complete':true,'status':status};}
  test('non-overlapping complete retrieval trials support advisory method, not grade',(){
    final rows=[for(var i=0;i<5;i++)trial(i)];final result=InterventionLearningR101.summarize(rows,'a',now)!;
    expect(result['preferred_routine'],'retrieval');expect(result['preferred_minutes'],isNull);expect(InterventionLearningR101.summarize(rows,'b',now),isNull);
  });
  test('negative, overlapping and conflicting trials cannot support a preference',(){
    expect(InterventionLearningR101.summarize([for(var i=0;i<5;i++)trial(i,status:'not_helpful')],'a',now)!['preferred_routine'],isNull);
    final a=trial(0);expect(InterventionLearningR101.summarize([a,{...a,'status':'not_helpful'},trial(1)],'a',now),isNull);
    expect(InterventionLearningR101.summarize([for(var i=0;i<5;i++){...trial(i),'created_at':a['created_at'],'feedback_at':a['feedback_at']}],'a',now),isNull);
  });
  test('manual private recovery stores only tombstone and prevents resurrection',(){
    final remote={'id':'n','updated_at':now.toIso8601String(),'deleted':true,'text':'old private'};
    final marker=PrivateRecoveryR123.additive(null,remote,'id')!;
    expect(marker['text'],isNull);expect(PrivateRecoveryR123.deleted(marker),true);
    expect(()=>PrivateRecoveryR123.requireWritable(marker),throwsStateError);
    expect(()=>PrivateRecoveryR123.additive(marker,{'id':'n','updated_at':now.toIso8601String(),'text':'new','title':'N'},'id'),throwsStateError);
    expect(PrivateRecoveryR123.additive(marker,remote,'id'),isNull);
  });
  test('same timestamp divergent private text requires review',(){
    final note={'id':'n','updated_at':now.toIso8601String(),'text':'one','title':'N'};
    expect(PrivateRecoveryR123.additive(note,note,'id'),isNull);
    expect(()=>PrivateRecoveryR123.additive(note,{...note,'text':'two'},'id'),throwsStateError);
  });
  test('snapshot redacts content and does not mutate active plan',(){
    final plan={'generated_at':now.toIso8601String(),'days':[{'date':'2026-12-10','scheduled_minutes':25,'unused_minutes':5,'blocks':[{'start_minute':500,'end_minute':525,'title':'private','id':'task-secret','done':true}]}],'auto_settings':{'enabled':true}};
    final snapshot=SavedPlanMetadataR123.project(plan);expect(snapshot.keys.toSet(),{'generated_at','days'});final day=(snapshot['days'] as List).single as Map;expect(day['capacity_minutes'],30);expect((day['blocks'] as List).single,{'start_minute':500,'end_minute':525});expect(plan['auto_settings'],isNotNull);
  });
  test('bounded actual image stream rejects overflow',()async{
    expect(await boundedImageR123(Stream.value([1,2,3]),3),[1,2,3]);await expectLater(boundedImageR123(Stream.fromIterable([[1,2],[3,4]]),3),throwsFormatException);
  });
}
