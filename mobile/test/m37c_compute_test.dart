import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/academic_assistant_r90.dart';
void main(){
 final rows=jsonDecode(File('../scripts/fixtures/academic_advanced_m37c.json').readAsStringSync()) as List;
 test('shared advanced domain vectors',(){for(final dynamic row in rows){final q=row['q'] as String;final r=AcademicNumericR211.answer(q,plus:true)!;expect(r['status'],row['status'],reason:q);if(row['status']=='ok'){final v=(row['value'] as num).toDouble();expect(r['method'],row['method']);expect(r['unit'],row['unit']);expect(r['value'],closeTo(v,v.abs()*1e-6+1e-30),reason:q);}else{expect(r.containsKey('value'),isFalse,reason:q);}}});
 test('Free cannot use advanced tool',(){for(final dynamic row in rows){expect(AcademicNumericR211.answer(row['q'] as String)?['status'],'restricted');}});
 test('existing local assistant advanced and tier restricted',(){const q='differentiate x^3 at x=2';expect(AcademicAssistantR90.answer(q,{},plus:true)['message'],contains('Approximate result: 12'));expect(AcademicAssistantR90.answer(q,{})['message'],contains('requires current Plus'));});
}
