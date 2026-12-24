import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
 const q='study tomorrow for 60 minutes from 08:00 to 12:00 for PHY 101';
 Map<String,dynamic> prior(String text)=>{'question':text,'generated':false,'premium':false,'answer':'What study window is available?'};
 test('course identity remains across duration, day, window and course corrections',(){
  final x=LogicalRouteM50A.resolve(q,null)!.single;expect(x['course_code'],'PHY 101');expect(x['minutes'],60);
  final d=LogicalRouteM50A.resolve('make it 45 minutes',prior(q))!.single;expect(d['course_code'],'PHY 101');expect(d['minutes'],45);
  final c=LogicalRouteM50A.resolve('correct the course to ENG 101',prior(q))!.single;expect(c['course_code'],'ENG 101');expect(c['minutes'],60);expect(c['start'],480);
  final w=LogicalRouteM50A.resolve('from 08:00 to 12:00',prior('study tomorrow for 60 minutes for PHY 101'))!.single;expect(w['course_code'],'PHY 101');expect(w['start'],480);
  expect(LogicalRouteM50A.resolve('actually use today',prior(q))!.single['course_code'],'PHY 101');
 });
 test('private scope is protected from generic generation',(){
  expect(LogicalRouteM50A.scopedPlanRequest(q,null),isTrue);
  expect(LogicalRouteM50A.scopedPlanRequest('study tomorrow for 999 minutes for PHY101',null),isTrue);
  expect(LogicalRouteM50A.scopedPlanRequest('make it 45 minutes',prior(q)),isTrue);
  expect(LogicalRouteM50A.scopedPlanRequest('Explain study planning',null),isFalse);
 });
}
