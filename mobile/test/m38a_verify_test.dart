import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/academic_assistant_r90.dart';
void main(){
 final rows=jsonDecode(File('../scripts/fixtures/academic_verification_m38a.json').readAsStringSync()) as List;
 test('shared verification vectors',(){for(final dynamic row in rows){final q=row['q'] as String;final r=AcademicNumericR211.answer(q,plus:true)!;expect(r['status'],row['status'],reason:q);expect(r['verification'],true);if(row['value']==null){expect(r.containsKey('value'),isFalse,reason:q);}else{final v=(row['value'] as num).toDouble();expect(r['value'],closeTo(v,v.abs()*1e-6),reason:q);expect(r['unit'],row['unit']);}expect(AcademicNumericR211.message(r),isNotEmpty);}});
 test('Free cannot use Plus verification',(){for(final dynamic row in rows){expect(AcademicNumericR211.answer(row['q'] as String)?['status'],'restricted');}});
 test('rechecked polynomial candidates',(){expect(AcademicNumericR211.answer('verify root x=3 in x^2=4',plus:true)?['candidates'],[-2.0,2.0]);});
 test('existing local assistant correction',(){const q='verify 2*3; result: 5';expect(AcademicAssistantR90.answer(q,{},plus:true)['message'],contains('Claim disagrees'));expect(AcademicAssistantR90.answer(q,{})['message'],contains('requires current Plus'));});
}
