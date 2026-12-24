import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_brain_r89.dart';
import 'package:campusos_mobile/services/academic_autopilot_m02.dart';

void main(){
  test('saved horizon availability excludes stale dates and invalid capacity',(){
    final date=DateTime(2026,12,9);
    expect(AcademicBrainR89.currentOverrides({'2026-12-08':90,'2026-12-09':0,'2026-12-10':45,'2026-12-11':12,'2026-12-22':240,'2026-12-23':90},date),{'2026-12-09':0,'2026-12-10':45,'2026-12-22':240});
  });

  final now=DateTime(2026,12,9,8);
  String ago(int d)=>now.subtract(Duration(days:d)).toIso8601String();
  Map<String,dynamic> session(String id,int days,int minutes,{String course='a'})=>{'id':id,'course_id':course,'topic':'Algebra','timed_minutes':minutes,'finished_at':ago(days)};
  Map<String,dynamic> q(String id,String topic,{String course='a'})=>{'id':id,'course_id':course,'topic':topic,'permission_confirmed':true,'source':'Private notes','question':'Question $id','explanation':'Explanation','options':['A','B','C','D'],'correct_index':0};
  Map<String,dynamic> attempt(String id,String question,String topic,bool correct,int days,{String course='a'})=>{'id':id,'created_at':ago(days),'results':[{'question_id':question,'course_id':course,'topic':topic,'correct':correct}]};
  Map<String,dynamic> edge(String from,String to,{bool confirmed=true})=>{'from':from,'to':to,'confirmed':confirmed};
  test('memory excludes foreign and future activity; no unknown mastery inference',(){
    final m=AcademicBrainR89.memory(courses:[{'id':'a'}],tasks:[],sessions:[session('s',1,30),session('f',-1,40),session('b',1,50,course:'b')],recall:[],attempts:[],bank:{},now:now,historyDays:14);
    final c=(m['courses'] as List).single;expect(c['weekly_minutes'],30);expect(c['unique_questions'],0);expect(c['preferred_minutes'],isNull);expect((m['topics'] as List).single['course_id'],'a');
  });
  test('links reject cycles, duplicates, unknown and unconfirmed nodes',(){
    expect(AcademicBrainR89.validatedLinks({'a','b','c'},[edge('a','b'),edge('b','c'),edge('c','a'),edge('a','b'),edge('c','x'),edge('b','a',confirmed:false)]).length,2);
  });
  test('risk signals combine upcoming deadline and unresolved evidence',(){
    final m=AcademicBrainR89.memory(courses:[{'id':'a'}],tasks:[{'id':'t','course_id':'a','kind':'exam','due_at':now.add(const Duration(days:10)).toIso8601String()}],sessions:[session('s',8,90)],recall:[],attempts:[attempt('x','q','Algebra',false,1)],bank:{},now:now,historyDays:null);
    final c=(m['courses'] as List).single;expect((c['outlook_signals'] as List).length,2);expect(c['priority'],greaterThanOrEqualTo(76));
  });
  test('course duration adapts only after distinct recorded days',(){
    expect(AcademicBrainR89.preferredMinutes([session('1',1,20),session('2',1,30),session('3',2,25)],now),25);
    expect(AcademicBrainR89.preferredMinutes([session('1',1,20),session('2',1,30),session('3',1,25)],now),isNull);
  });
  test('selection respects question identity, stale evidence and authorized questions',(){
    final questions=[q('1','A'),q('2','B'),q('3','C'),{...q('4','D'),'permission_confirmed':false},q('5','E')];
    final results=AcademicBrainR89.selectQuestions(questions,[attempt('x','1','A',false,1),attempt('y','2','B',true,1),attempt('z','3','C',false,1,course:'other'),attempt('old','5','E',false,30)],now,historyDays:14);
    expect(results.first['id'],'1');expect(results.last['id'],'2');expect(results.map((v)=>v['id']),containsAll(['3','5']));expect(results.map((v)=>v['id']),isNot(contains('4')));
  });
  test('horizon respects unavailable dates, lecture and commitment boundaries',(){
    final tomorrow=AcademicAutopilotM02.dayKey(now.add(const Duration(days:1)));
    final m=AcademicBrainR89.horizon(now:now,days:4,budget:90,start:480,end:720,lectures:[{'day':now.weekday,'start_minute':500,'end_minute':560}],commitments:[[600,660]],overrides:{tomorrow:0},candidates:(d){final key=AcademicAutopilotM02.dayKey(d);return [{'id':'$key::task::x','kind':'task','task_kind':'assignment','title':'Assignment'},{'id':'$key::weak::x','kind':'m02_review','title':'Revision'}];});
    final days=m['days'] as List;expect(days[1]['blocks'],isEmpty);expect(m['capacity_minutes'],270);expect((m['scheduled_minutes'] as int)+(m['unused_minutes'] as int),270);
    final blocks=days.expand((d)=>d['blocks'] as List).toList();expect(blocks.where((b)=>b['kind']=='task').length,1);expect(blocks.where((b)=>b['kind']=='m02_review').length,2);
    for(final b in days.first['blocks']){expect(b['start_minute']>=560||b['end_minute']<=500,true);expect(b['start_minute']>=660||b['end_minute']<=600,true);}
  });
  test('horizon rejects malformed budgets',(){expect(()=>AcademicBrainR89.horizon(now:now,days:15,budget:90,start:480,end:720,lectures:[],commitments:[],candidates:(_)=>[]),throwsArgumentError);});
}
