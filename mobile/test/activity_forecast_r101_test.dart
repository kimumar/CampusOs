import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/activity_forecast_r101.dart';
import 'package:campusos_mobile/services/intervention_learning_r101.dart';
void main(){
 test('stable history and sparse evidence',(){
  expect(ActivityForecastR101.evaluate(List.filled(12,100),12),isNull);
  final result=ActivityForecastR101.evaluate(List.filled(12,100),35)!;
  expect(result['forecast_minutes'],100);expect(result['holdout_mae'],0);expect(result['empirical_low'],100);
 });
 test('changed routine abstains',(){final r=ActivityForecastR101.evaluate([100,100,100,100,100,100,100,100,100,100,300,300],30);expect(r?['forecast_minutes'],isNull);});
 test('completed independent trials only',(){
  final now=DateTime.utc(2026,12,10);final rows=[for(var i=0;i<5;i++) {'id':'$i','course_id':'c','observation_complete':true,'status':'helpful','minutes':25,'baseline_days':2,'baseline_minutes':20,'observed_minutes':40,'created_at':now.subtract(Duration(days:30-i*5)).toIso8601String(),'feedback_at':now.subtract(Duration(days:28-i*5)).toIso8601String()}];
  final r=InterventionLearningR101.summarize(rows,'c',now)!;expect(r['preferred_minutes'],25);expect(InterventionLearningR101.summarize(rows.take(2).toList(),'c',now),isNull);
 });
}
