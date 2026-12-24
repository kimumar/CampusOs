import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
import 'package:campusos_mobile/services/chat_vault_r161.dart';
void main(){
 Map<String,dynamic> prior(String q)=>{'question':q,'generated':false,'premium':false,'answer':'untrusted prior answer'};
 Map<String,dynamic> step(String q,String p,{String? earlier})=>LogicalRouteM50A.resolve(q,prior(p),earlier:earlier==null?null:prior(earlier))!.single;
 const plan='study today for 60 minutes from 18:00 to 20:00';
 test('explicit correction preserves all unrelated fields',(){
  final day=step('actually, use tomorrow',plan);expect(day['day'],'tomorrow');expect(day['minutes'],60);expect(day['start'],1080);expect(day['end'],1200);
  final corrected=step('correct the duration to 45 minutes','actually, use tomorrow',earlier:plan);expect(corrected['minutes'],45);expect(corrected['day'],'tomorrow');
  expect(step('actually use 241 minutes',plan)['kind'],'reasoning');expect(step('correct the study window to 08:00 to 09:30',plan)['start'],480);
 });
 test('course changes stay scoped; generated and ambiguous anchors refused',(){
  final doc=step('correct the course to ENG 101','compare the evidence for force vs mass from my notes for PHY 101');expect(doc['topics'],['force','mass']);expect(doc['course_code'],'ENG 101');expect(doc['answer_mode'],'evidence');
  expect(step('actually use ENG 101','show my tasks for PHY 101')['question'],'show my tasks for ENG 101');
  expect(LogicalRouteM50A.resolve('actually use tomorrow',{...prior(plan),'generated':true})!.single['kind'],'reasoning');
  expect(step('actually use 45 minutes','compare study today for 30 vs 60 minutes from 18:00 to 20:00')['kind'],'reasoning');
 });
 test('protected revision duration correction',(){final anchor={'generated':false,'premium':false,'intent':null,'destination':null,'answer':ChatHistoryR161.starterRevisionPlaceholder};expect(ChatHistoryR161.starterRevisionRequest('correct the duration to 30 minutes',anchor),{'valid':true,'minutes':30});expect(ChatHistoryR161.starterRevisionRequest('actually use 240 minutes',anchor)!['valid'],false);expect(ChatHistoryR161.starterRevisionRequest('correct the duration to 30 minutes',{...anchor,'generated':true}),isNull);});
 test('independent result correction',(){
  expect(step('correct the result to 5','calculate 2+3')['text'],contains('agrees within numerical precision'));
  expect(step('correct the result to 6','calculate 2+3')['text'],contains('does not agree'));
  expect(step('correct the result to 4','calculate 1/0')['text'],contains('could not safely'));
 });
}
