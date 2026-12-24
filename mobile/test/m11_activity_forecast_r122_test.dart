import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/activity_forecast_r101.dart';
import 'package:campusos_mobile/services/academic_autopilot_m02.dart';
import 'package:campusos_mobile/services/academic_brain_r89.dart';
import 'package:campusos_mobile/services/academic_assistant_r90.dart';
import 'package:campusos_mobile/services/account_scope.dart';

final now=DateTime(2026,12,10,12);
Map<String,dynamic> session(int day,int minutes,{String? id,String course='a'})=>{
  'id':id??'s$day','finished_at':DateTime(now.year,now.month,now.day-day,8).toIso8601String(),
  'timed_minutes':minutes,'course_id':course,'topic':'Recorded topic'};
List<Map<String,dynamic>> stable({String course='a'})=>[
  for(var i=1;i<=12;i++) ...[session(i*7,50,course:course),session(i*7-1,50,course:course)]];
Map<String,dynamic> memory(List<Map<String,dynamic>> rows,int? days)=>AcademicBrainR89.memory(
  courses:[{'id':'a','code':'A1','title':'Mechanics'},{'id':'b','code':'B1','title':'Physics'}, {'id':'d','is_deleted':true}],
  tasks:[],sessions:rows,recall:[],attempts:[],bank:{},now:now,historyDays:days);
void main(){
  tearDown(AccountScope.clear);
  test('stable complete history has distinct calibration and validation metrics',(){
    final r=ActivityForecastR101.assess(List.filled(12,100),24);
    expect(r['forecast_status'],ActivityForecastR101.available);expect(r['forecast_minutes'],100);
    expect(r['selection_weeks'],3);expect(r['calibration_weeks'],2);expect(r['validation_weeks'],4);
    expect(r['holdout_covered'],4);expect(r['holdout_mae'],0);expect(r['baseline_mae'],0);
    expect(r['empirical_low'],100);expect(r['empirical_high'],100);
    expect(ActivityForecastR101.explanation(r),contains('not a probability'));
  });
  test('invalid and thin input never becomes a model',(){
    for(final weeks in [<int>[],List.filled(9,100),List.filled(13,100),[0,...List.filled(11,100)], [100,0,0,0,...List.filled(8,100)],[10081,...List.filled(11,100)]]){
      expect(ActivityForecastR101.assess(weeks,24)['forecast_status'],ActivityForecastR101.insufficient);
    }
    expect(ActivityForecastR101.evaluate(List.filled(12,100),13),isNull);
    expect(ActivityForecastR101.evaluate(List.filled(12,100),85),isNull);
  });
  test('recent distribution change and validation failure abstain without numeric predictions',(){
    final drift=ActivityForecastR101.assess([...List.filled(10,100),300,300],24);
    expect(drift['forecast_status'],ActivityForecastR101.changedRoutine);expect(drift['forecast_minutes'],isNull);
    final poor=ActivityForecastR101.assess([...List.filled(8,100),110,100,110,100],24);
    expect(poor['forecast_status'],ActivityForecastR101.poorCoverage);expect(poor['holdout_covered'],0);
    expect(poor['forecast_minutes'],isNull);expect(poor['empirical_low'],isNull);
  });
  test('held-out targets cannot reselect method or widen calibrated range',(){
    final good=ActivityForecastR101.assess([80,80,60,140,80,160,100,60,120,80,160,140],24);
    expect(good['method'],1);expect(good['forecast_status'],ActivityForecastR101.available);
    expect(good['holdout_covered'],3);expect(good['holdout_mae'],30);expect(good['baseline_mae'],50);
    expect(good['forecast_minutes'],127);expect(good['empirical_low'],74);expect(good['empirical_high'],180);
    final bad=ActivityForecastR101.assess([100,100,160,160,80,160,80,160,80,80,160,160],24);
    expect(bad['method'],1);expect(bad['forecast_status'],ActivityForecastR101.worseThanBaseline);
    expect(bad['forecast_minutes'],isNull);expect(bad['holdout_mae'],47);expect(bad['baseline_mae'],40);
    final changed=ActivityForecastR101.assess([80,80,60,140,80,160,100,60,100,100,100,100],24);
    expect(changed['method'],good['method']);expect(changed['calibration_radius'],good['calibration_radius']);
  });
  test('pre-record weeks are not fabricated and Free history is bounded',(){
    final full=AcademicAutopilotM02.studyForecast(stable(),now)!;
    expect(full['history_weeks'],12);expect(full['forecast_minutes'],100);
    final sparse=AcademicAutopilotM02.studyForecast([for(var day=1;day<=14;day++)session(day,25)],now)!;
    expect(sparse['history_weeks'],2);expect(sparse['forecast_minutes'],isNull);
    final free=AcademicAutopilotM02.studyForecast(stable(),now,historyDays:14)!;
    expect(free['forecast_minutes'],isNull);expect(free['recent_minutes'],100);
  });
  test('partial initial week not padded and stale routine withheld',(){
    final rows=stable().where((r)=>r['id']!='s84').toList();
    expect(AcademicAutopilotM02.studyForecast(rows,now)!['history_weeks'],11);
    final stale=stable().where((r)=>DateTime.parse(r['finished_at'] as String).isBefore(now.subtract(const Duration(days:15)))).toList();
    expect(AcademicAutopilotM02.studyForecast(stale,now)!['forecast_status'],ActivityForecastR101.staleEvidence);
  });
  test('duplicate, conflicting, deleted, invalid and current/future sessions do not inflate forecast',(){
    final good=stable();
    final rows=[...good,good.first,session(1,100,id:'conflict'),session(1,200,id:'conflict'),
      {...session(1,100,id:'deleted'),'deleted':true},{...session(1,100,id:'archived'),'archived':true},
      session(1,-5,id:'negative'),session(1,1441,id:'invalid'),session(0,500),session(-1,500)];
    final r=AcademicAutopilotM02.studyForecast(rows,now)!;
    expect(r['recent_minutes'],100);expect(r['forecast_minutes'],100);
  });
  test('out-of-window duplicate and inactive course cannot validate conflicting evidence',(){
    final rows=[...stable(),session(1,500,id:'extra'),session(-1,500,id:'extra'),session(1,500,id:'deleted-course',course:'d')];
    final r=AcademicAutopilotM02.studyForecast(rows,now,activeCourseIds:{'a'})!;
    expect(r['recent_minutes'],100);expect(r['forecast_minutes'],100);
    final c=(memory(rows,null)['courses'] as List).singleWhere((c)=>c['course_id']=='a');
    expect(c['validated_activity'],100);
  });
  test('impossible daily total is not capped into valid minutes',(){
    final r=AcademicAutopilotM02.studyForecast([...stable(),session(1,800,id:'x'),session(1,800,id:'y')],now)!;
    expect(r['forecast_status'],ActivityForecastR101.invalidEvidence);expect(r['forecast_minutes'],isNull);expect(r['recent_minutes'],100);
  });
  test('course memory isolates records and assistant presents the same evidence, not grades',(){
    final m=memory([...stable(),...stable(course:'d').map((r)=>{...r,'id':'d${r['id']}'}),session(1,500,id:'other',course:'foreign')],null);
    final c=(m['courses'] as List).singleWhere((c)=>c['course_id']=='a');
    expect(c['validated_activity'],100);expect(c['activity_forecast_explanation'],contains('4/4'));
    expect(AcademicAssistantR90.answer('Forecast A1',m)['message'],contains(c['activity_forecast_explanation']));
    expect(AcademicAssistantR90.answer('Forecast',m)['message'],contains('Select one course'));
    expect(AcademicAssistantR90.answer('Predict my grades A1',m)['route'],'cgpa');
    final free=(memory(stable(),14)['courses'] as List).singleWhere((c)=>c['course_id']=='a');
    expect(free['validated_activity'],isNull);
  });
  test('account switch, mutation and policy change invalidate cached results',(){
    AccountScope.activate('00000000-0000-0000-0000-000000000001');
    final rows=stable();expect(AcademicAutopilotM02.studyForecast(rows,now)!['forecast_minutes'],100);
    rows.singleWhere((r)=>r['id']=='s84')['deleted']=true;
    expect(AcademicAutopilotM02.studyForecast(rows,now)!['history_weeks'],11);
    AccountScope.activate('00000000-0000-0000-0000-000000000002');
    expect(AcademicAutopilotM02.studyForecast([],now),isNull);
    expect(AcademicAutopilotM02.studyForecast(stable(),now,historyDays:14)!['forecast_minutes'],isNull);
  });
}
