import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
  final rows=jsonDecode(File('../scripts/fixtures/propositional_r317.json').readAsStringSync()) as List;
  for(final row in rows){test(row['q'] as String,(){final q=row['q'] as String;final result=AcademicNumericR211.propositionalQuestion(q)!;expect(result['status'],row['status']);if(row['counts']!=null)expect([result['assignments'],result['satisfying'],result['support']],row['counts']);if(row['counterexample']!=null)expect(result['counterexample'],row['counterexample']);final steps=LogicalRouteM50A.resolve(q,null)!;expect(steps.single['kind'],'reasoning');expect(steps.single['text'],result['message']);});}
}
