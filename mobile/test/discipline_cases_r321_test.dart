import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){final rows=jsonDecode(File('../scripts/fixtures/discipline_cases_r321.json').readAsStringSync()) as List;for(final (i,row) in rows.indexed){test('discipline case $i',(){final q=row['q'] as String;expect(AcademicNumericR211.disciplineCase(q,plus:false)!['status'],'restricted');final result=AcademicNumericR211.disciplineCase(q,plus:true)!;expect(result['status'],row['status']);if(row['expected']!=null)expect(result['message'],contains(row['expected']));final steps=LogicalRouteM50A.resolve(q,null)!;expect(steps.single['discipline_case'],true);expect(LogicalRouteM50A.generationResidual(steps),isNull);});}}
