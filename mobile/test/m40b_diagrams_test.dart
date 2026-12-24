import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_visual_m40a.dart';
import 'package:campusos_mobile/screens/visual_preview_r182.dart';
void main(){
 final f=jsonDecode(File('../scripts/fixtures/academic_diagram_m40b.json').readAsStringSync()) as Map;
 test('Shared canonical diagram and local sequence conformance',(){
  for(final r in f['vectors'] as List){if(r['valid']==true){expect(AcademicVisualR182.validate(r['canonical']),r['canonical']);if(r['raw']['version']==1)expect(AcademicVisualR182.validate(r['raw']),r['canonical']);}else{expect(()=>AcademicVisualR182.validate(r['raw']),throwsFormatException);}}
  for(final r in f['commands'] as List){final q=r['q'] as String;expect(AcademicVisualM40A.build(q)?['status'],'restricted');final a=AcademicVisualM40A.build(q,plus:true)!;expect(a['status'],r['valid']==true?'ok':'unsupported',reason:q);if(r['valid']==true){final d=AcademicVisualR182.validate(a['drawing']);expect(d['description'],a['summary']);expect((d['objects'] as List).where((x)=>x['kind']=='line').length,3*(q.split('>').length-1));}else{expect(a['drawing'],isNull);}}
 });
 testWidgets('Existing canvas exposes accessible component flow description',(tester)async{final r=AcademicVisualM40A.build('diagram: Pump > Tank > Outlet',plus:true)!;await tester.pumpWidget(MaterialApp(home:Scaffold(body:AcademicVisualPreviewR182(drawing:r['drawing'] as Map<String,dynamic>))));expect(find.text('Component flow sketch'),findsOneWidget);expect(find.text('Directed sequence: Pump → Tank → Outlet'),findsOneWidget);expect(tester.takeException(),isNull);});
}
