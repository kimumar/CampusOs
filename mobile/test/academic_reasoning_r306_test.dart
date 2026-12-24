import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
 final old=jsonDecode(File('../scripts/fixtures/m52b_premises_r305.json').readAsStringSync()) as List;
 for(final v in old){test('premise parity ${v['name']}',(){final r=AcademicNumericR211.composePremises(v['facts'],v['rules'],v['query']);expect(r['status'],v['status']);expect(r['query_support'],v['support']);expect(r['conflicts'],v['conflicts']??[]);expect(r['missing_direct_premises'],v['missing']??[]);expect((r['trace'] as List).map((x)=>x['literal']).toList(),v['trace']);});}
 final vectors=jsonDecode(File('../scripts/fixtures/m52b_r306.json').readAsStringSync()) as List;
 for(final v in vectors){test('controlled premise ${v['q']}',(){expect(AcademicNumericR211.explainPremiseQuestion(v['q'] as String)['status'],v['status']);});}
 test('one turn authorized-context route',(){final q=vectors.first['q'] as String,prior=<String,dynamic>{'question':vectors.first['q'],'generated':false,'premium':false};expect(LogicalRouteM50A.resolve(q,null)?.single['kind'],'reasoning');expect(LogicalRouteM50A.resolve('What if not demand rises?',prior)?.single['text'],contains('Hypothetical assumptions'));expect(LogicalRouteM50A.premiseStep('What if not demand rises?',{...prior,'generated':true}),isNull);expect(LogicalRouteM50A.resolve('Why does other fact follow?',prior)?.single['text'],contains('Which conclusion'));});
}
