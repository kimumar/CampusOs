import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
import 'package:campusos_mobile/services/academic_visual_m40a.dart';
import 'package:campusos_mobile/services/academic_autopilot_m02.dart';
void main(){
 const q='worked calculation: revenue=80*12; cost=650; profit=revenue-cost';
 test('checked worked chain and rejection',(){expect(AcademicNumericR211.structuredComparison(q)?['value'],310);for(final x in ['a=b; b=2','a=1; a=2','a=0; b=1/a','a=2; b=3','a=1; b=eval(a)']) {
   expect(AcademicNumericR211.structuredComparison('worked calculation: $x')?['status'],'unsupported');
 }});
 test('same chat what if recomputes only supplied literal',(){final prior={'question':q,'generated':false,'premium':false};final x=LogicalRouteM50A.resolve('what if cost=700?',prior);expect(x?.single['text'],contains('260'));expect(LogicalRouteM50A.resolve('what if profit=999?',prior)?.single['text'],contains('explicit numerical input'));expect(LogicalRouteM50A.resolve('what if cost=700?',{...prior,'premium':true}),isNull);});
 test('parameterized simulation and current tier',(){const q='simulate: y=m*x; constants m=10; x=0..8; y=0..80';expect(AcademicVisualM40A.build(q,plus:false)?['status'],'restricted');final s=AcademicVisualM40A.build(q,plus:true)!;expect(s['status'],'ok');expect(AcademicVisualM40A.simulationValue(s,40),'x = 4; y = 40');expect(AcademicVisualM40A.build('simulate: y=m*x; constants m=10,x=1; x=0..8; y=0..80',plus:true)?['status'],'unsupported');});
 test('planner coverage distinguishes allocated time from mastery',(){final preview={'blocks':[{'preferred_minutes':30,'planned_minutes':20}],'unscheduled':[{'id':'x'}],'scheduled_minutes':20};expect(AcademicAutopilotM02.reviewCoverage(preview,20),contains('1 selected items without a block; 1 shortened blocks'));expect(AcademicAutopilotM02.reviewCoverage(preview,20),contains('not predicted grades'));});
}
