import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/grade_calculator.dart';
import 'package:campusos_mobile/services/academic_mission_planner.dart';
void main(){
 test('weighted target arithmetic, infeasible goal and invalid input',(){
  final g=GradeCalculator.goalRequirement(scale:5,previous:3,previousUnits:40,currentUnits:5,target:3.1)!;
  expect(g['required_average'],closeTo(3.9,1e-9));expect(g['feasible'],true);
  expect(GradeCalculator.goalRequirement(scale:5,previous:3,previousUnits:40,currentUnits:5,target:4.9)!['feasible'],false);
  expect(GradeCalculator.goalRequirement(scale:5,previous:double.nan,previousUnits:40,currentUnits:5,target:4),isNull);
 });
 test('urgency precedes credits; credits break ties',(){
  final c=<Map<String,dynamic>>[{'id':'a','priority':10,'course_units':2},{'id':'b','priority':10,'course_units':4},{'id':'c','priority':90,'course_units':1}];
  expect(AcademicMissionPlanner.select(c).map((x)=>x['id']).toList(),['c','b','a']);expect(c.first['id'],'a');
 });
}
