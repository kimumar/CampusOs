import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_visual_m40a.dart';
import 'package:campusos_mobile/screens/visual_preview_r182.dart';

void main(){
  final rows=jsonDecode(File('../scripts/fixtures/academic_visual_m40a.json').readAsStringSync()) as List;
  test('Shared explicit equation, plot, chart, unit and denial vectors',(){
    for(final dynamic row in rows){
      final q=row['q'] as String,r=AcademicVisualM40A.build(q,plus:true)!;
      expect(r['status'],row['status'],reason:q);expect(AcademicVisualM40A.build(q)?['status'],'restricted',reason:q);
      if(row['status']!='ok'){expect(r['drawing'],isNull);continue;}
      if(row['equation']!=null)expect(r['equation'],row['equation'],reason:q);
      if(r['drawing']!=null){final d=AcademicVisualR182.validate(r['drawing']),objs=d['objects'] as List;expect(objs.length,lessThanOrEqualTo(128));expect(r['summary'],isNotEmpty);
        if(row['labels']!=null)for(final t in row['labels'] as List){expect(objs.any((o)=>o['kind']=='text'&&o['text']==t),isTrue,reason:q);}
        if(row['join']!=null){final samples=r['samples'] as List;expect(samples.length,81);expect(objs.any((o)=>o['color']=='blue'&&o['kind']=='line'),row['join'],reason:q);if(row['points']!=null)expect(samples.where((p)=>p[1]!=null).length,row['points']);if(row['join']==false)expect(objs.where((o)=>o['color']=='blue').every((o)=>o['kind']=='circle'),isTrue);for(final v in (row['samples'] as List? ?? [])){final got=samples[v[0] as int];for(var j=0;j<2;j++){final want=v[j+1];if(want==null){expect(got[j],isNull,reason:q);}else{expect(got[j],closeTo(want as num,1e-8*(want.abs()>1?want.abs():1)),reason:q);}}}}
        if(row['values']!=null)expect(r['values'],row['values'],reason:q);
      }
    }
    expect(AcademicVisualM40A.build('unrelated'),isNull);
  });
  testWidgets('Existing canvas renders local graph with semantics', (tester) async {
    final r=AcademicVisualM40A.build('plot: y=1/x; x=-2..2; y=-5..5',plus:true)!;
    await tester.pumpWidget(MaterialApp(home:Scaffold(body:AcademicVisualPreviewR182(drawing:r['drawing'] as Map<String,dynamic>,notice:r['message'] as String))));
    expect(find.byType(CustomPaint),findsWidgets);expect(find.text('Function plot — numerical samples'),findsOneWidget);expect(find.textContaining('Separate points'),findsOneWidget);expect(tester.takeException(),isNull);
  });
}
