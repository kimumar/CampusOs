import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/horizon_policy_r125.dart';
import 'package:campusos_mobile/services/academic_brain_r89.dart';
import 'package:campusos_mobile/services/academic_autopilot_m02.dart';
import 'package:campusos_mobile/services/saved_plan_metadata_r123.dart';

void main(){
  final now=DateTime(2026,12,10,9);
  final today=HorizonPolicyR125.dateKey(now);
  Map<String,dynamic> row(DateTime day,String key,{String kind='m02_review',int p=40})=>{'id':'${HorizonPolicyR125.dateKey(day)}::$key','kind':kind,'priority':p,'done':false,'version':2};
  Map<String,dynamic> session(String id,int n,{String mission='',DateTime? finished})=>{'id':id,'mission_id':mission,'timed_minutes':n,'finished_at':(finished??now).toIso8601String()};
  test('partial and completed counters plus independent sessions; matching sessions not double counted',(){
    final mission='$today::review::a';
    final history=<Map<String,dynamic>>[{'id':mission,'minutes':35,'done':false},{'id':mission,'minutes':35,'done':false},{'id':'$today::review::b','minutes':20,'done':true}];
    final activity=[session('a',20,mission:mission),session('b',25,mission:mission),session('c',15),session('c',15),session('future',100,finished:now.add(const Duration(minutes:1))),session('old',80,finished:now.subtract(const Duration(days:1))),session('bad',25),session('bad',30)];
    expect(HorizonPolicyR125.usedToday(now,history,activity),80);
  });
  test('capacity saturates at 240 and never counts future or deleted entries',(){
    expect(HorizonPolicyR125.usedToday(now,[],[session('a',200),session('b',100),{...session('deleted',100),'deleted':true}]),240);
    expect(HorizonPolicyR125.usedToday(now,[],[{...session('a',20),'is_deleted':true},session('b',-5)]),0);
  });
  test('completed review is excluded for today and tomorrow; still open task not falsely completed',(){
    final history=[{...row(now,'weak::a'),'done':true},{...row(now,'task::x',kind:'task'),'done':true}];
    List<Map<String,dynamic>> rows(DateTime d)=>[row(d,'weak::a'),row(d,'task::x',kind:'task')];
    expect(HorizonPolicyR125.candidates(now,now,rows(now),history,{}),isEmpty);
    final tomorrow=DateTime(2026,12,11);
    expect(HorizonPolicyR125.candidates(tomorrow,now,rows(tomorrow),history,{}).map((r)=>r['kind']),['task']);
    final later=DateTime(2026,12,12);
    expect(HorizonPolicyR125.candidates(later,now,rows(later),history,{}).length,2);
  });
  test('expired prior suggestions reoffer only existing eligible candidates, carry clears on real completion',(){
    final yesterday=DateTime(2026,12,9);
    final prior={'days':[{'date':'2026-12-09','blocks':[{...row(yesterday,'weak::a'),'end_minute':600},{...row(yesterday,'deleted'),'end_minute':600}]}]};
    final rows=[row(now,'weak::a'),row(now,'weak::b')];
    final next=HorizonPolicyR125.candidates(now,now,rows,[],prior);
    expect(next.first['priority'],52);expect(next.first['horizon_carry_from'],'2026-12-09');expect(next.length,2);
    final future={'days':[{'date':'2026-12-11','blocks':[{...next.first,'id':'2026-12-11::weak::a','end_minute':600}]}]};
    final history=[{...row(now,'weak::a'),'done':true}];
    final later=DateTime(2026,12,12);
    expect(HorizonPolicyR125.candidates(later,now,[row(later,'weak::a')],history,future).single['horizon_carry'],isNull);
  });
  test('sub-block remaining capacity is retained as unused and no overlapping or past blocks are made',(){
    final plan=AcademicBrainR89.horizon(now:now,days:2,budget:90,start:480,end:720,lectures:[],commitments:[],overrides:{today:10},candidates:(d)=>[row(d,'weak::a')]);
    final first=(plan['days'] as List).first;expect(first['blocks'],isEmpty);expect(first['unused_minutes'],10);expect(plan['capacity_minutes'],100);
  });
  test('urgent same-day deadline beats discretionary priority; elapsed exam excluded',(){
    final rows=[row(now,'weak::high',p:100),{...row(now,'task::exam',kind:'task'),'task_kind':'exam','deadline_at':DateTime(2026,12,10,9,30).toIso8601String()}, {...row(now,'task::past',kind:'task'),'task_kind':'exam','deadline_at':DateTime(2026,12,10,8).toIso8601String()}];
    final plan=AcademicBrainR89.horizon(now:now,days:1,budget:90,start:480,end:720,lectures:[],commitments:[],candidates:(_)=>rows);
    final blocks=(plan['days'] as List).single['blocks'] as List;
    expect(blocks.first['id'],'$today::task::exam');expect(blocks.first['end_minute'],570);expect(blocks.any((b)=>b['id']=='$today::task::past'),false);
  });
  test('overdue assignment is explicitly catch-up, never an invented deadline',(){
    final task={...row(now,'task::late',kind:'task'),'task_kind':'assignment','deadline_at':DateTime(2026,12,9,10).toIso8601String()};
    final plan=AcademicAutopilotM02.schedule([task],[],now,now,45);
    expect((plan['blocks'] as List).single['overdue_recovery'],true);
    expect(task['done'],false);
  });
  test('schedule projection strips private activity, identity, carry and completion flags',(){
    final plan=AcademicBrainR89.horizon(now:now,days:1,budget:90,start:480,end:720,lectures:[],commitments:[],candidates:(d)=>[{...row(d,'secret'),'title':'private'}]);
    plan['generated_at']=now.toUtc().toIso8601String();plan['auto_settings']={'enabled':true};
    final projected=SavedPlanMetadataR123.project(plan);
    final block=((projected['days'] as List).single['blocks'] as List).single as Map;
    expect(block.keys.toSet(),{'start_minute','end_minute'});expect(projected.containsKey('auto_settings'),false);
  });
}
