import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_visual_m40a.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
import 'package:campusos_mobile/screens/visual_preview_r182.dart';

void main(){
  test('Recorded concept maps and paths, scope and denial',(){
    final rows=jsonDecode(File('../scripts/fixtures/concept_graph_r340.json').readAsStringSync()) as List;
    for(final row in rows){final q=row['q'] as String,r=AcademicVisualM40A.build(q,plus:true)!;expect(r['status'],row['status'],reason:q);expect(AcademicVisualM40A.build(q)!['status'],'restricted');if(row['status']=='ok'){expect((r['graph']['nodes'] as List).map((n)=>n['id']).toList(),row['nodes']);expect(r['graph']['edges'],row['edges']);expect(AcademicVisualR182.validate(r['drawing']),r['drawing']);expect(r['message'],contains('Not independently reviewed'));}else{expect(r['drawing'],isNull);}}
  });
  test('Residual scalar equality validation and tier denial',(){
    final base=<String,dynamic>{'intent':null,'destination':null,'premium':false,'generated':true,'verified':false,'source_kind':'general_knowledge','source_sha256':null,'evidence':'','generation_tier':'plus'};
    for(final q in ['**2×3 = 6**','- 10 ÷ 2 = 5','1. 2^3 = 8','`2+2=4`','1e-3 = 0.001','2+2=2*2','−2 × −3 = 6','0.1+0.2=0.3']){expect(LogicalRouteM50A.residualAnswer({...base,'answer':q},plus:true),contains('equalities checked locally'),reason:q);}
    for(final q in ['**2×3 = 7**','- 10 ÷ 2 = 6','1. 2^3 = 9','`2+2=5`','1e-3 = 0.01','2+2=2*3','0=1e-10','1e309=0','1/0=0','2+2=4\n**3*3=8**']){expect(LogicalRouteM50A.residualAnswer({...base,'answer':q},plus:true),isNull,reason:q);}
    expect(LogicalRouteM50A.residualAnswer({...base,'answer':'2+2=4'},plus:false),isNull);
  });
  testWidgets('Existing typed canvas renders graph semantics', (tester)async{
    final r=AcademicVisualM40A.build('concept map: subtext',plus:true)!;
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:AcademicVisualPreviewR182(drawing:r['drawing'],notice:r['message']))));
    expect(find.byType(CustomPaint),findsWidgets);expect(find.text('Recorded concept map'),findsOneWidget);expect(tester.takeException(),isNull);
  });
}
