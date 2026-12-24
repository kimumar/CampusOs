import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/academic_assistant_r90.dart';

void main(){
  final vectors=jsonDecode(File('../scripts/fixtures/academic_numeric_r211.json').readAsStringSync()) as List;
  for(final dynamic row in vectors){test('scalar ${row['q']}',(){final r=AcademicNumericR211.answer(row['q'] as String);expect(r?['status'],row['status']);if(row['status']=='ok'){final n=(row['value'] as num).toDouble();final result=r!;expect(result['value'],closeTo(n,1e-12*(n.abs()>1?n.abs():1)));expect(result['unit'],row['unit']);}});}
  test('bounded local assistant without stored courses',(){final r=AcademicAssistantR90.answer('convert 36 km/h to m/s',{});expect(r['message'],contains('10'));expect(r['route'],'');expect(AcademicAssistantR90.answer('calculate my CGPA',{})['route'],'cgpa');});
  test('nesting and magnitude limits',(){for(final q in ['${List.filled(20,'(').join()}1${List.filled(20,')').join()}','${List.filled(90,'1+').join()}1','2^101','0^-1']){expect(AcademicNumericR211.answer(q)?['status'],'unsupported');}});
}
