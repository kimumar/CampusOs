import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_visual_m40a.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';

void main(){
 final fixtures=jsonDecode(File('../scripts/fixtures/named_simulations_r320.json').readAsStringSync()) as List;
 for(final dynamic f in fixtures){test('${f['q']} @ ${f['index']??'invalid'}',(){
  final q=f['q'] as String;
  expect(AcademicVisualM40A.build(q,plus:false)!['status'],'restricted');
  final r=AcademicVisualM40A.build(q,plus:true)!;expect(r['status'],f['status']??'ok');if(r['status']!='ok')return;
  final rows=r['modelRows'] as List;expect(rows.length,81);final i=f['index'] as int,row=rows[i];
  expect(row['x'],closeTo(f['x'] as num,1e-8));expect(row['y'],closeTo(f['y'] as num,1e-8));
  for(var j=0;j<(f['values'] as List).length;j++){expect(row['details'][j][1],closeTo(f['values'][j] as num,1e-8));}
  expect(AcademicVisualM40A.simulationValue(r,i),isNotNull);expect(AcademicVisualM40A.simulationValue(r,81),isNull);
  expect((AcademicVisualM40A.simulationDrawing(r,i)!['objects'] as List).last['color'],'red');expect(AcademicVisualM40A.simulationDrawing(r,0),isNot(AcademicVisualM40A.simulationDrawing(r,80)));
 });}
 final body=['Federalism is a system of divided authority.','Federalism arguments: Regional autonomy is a recorded argument.','Federalism evidence: A lecture comparison is described.','Federalism counterarguments: Coordination costs are a recorded concern.','Federalism limitations: The comparison omits cost data.','Federalism applications: The lecture uses a regional administration example.','Federalism facts: The handout reports a dated event.','Federalism opinions: The author prefers regional autonomy.','Federalism theories: A theory predicts different regional choices.'].join('\n');
 final notes=<Map<String,dynamic>>[{'id':'n1','title':'Allowed lecture','text':body,'updated_at':'2026-01-01T00:00:00Z','course_id':'allowed'},{'id':'n2','title':'Denied lecture','text':'Federalism evidence: SECRET OTHER COURSE.','updated_at':'2026-01-01T00:00:00Z','course_id':'denied'}];
 test('Source essay and claim review use existing authorized course route',(){
  for(final mode in ['essay','claim_review']){final q=mode=='essay'?'write an essay on federalism from my notes for POL101':'compare recorded viewpoints on federalism from my notes for POL101';final r=LogicalRouteM50A.resolve(q,null)!;expect(r.single['answer_mode'],mode);expect(r.single['course_code'],'POL101');}
 });
 test('Six source-backed essay headings; deny other course',(){final rows=AcademicDocumentIndexR214.lectureStatements(notes,'Federalism','essay',{'allowed'},courseId:'allowed');expect(rows.length,6);final combined=AcademicDocumentIndexR214.combineAcademicSources([],rows,'essay');expect(combined.length,6);final answer=AcademicDocumentIndexR214.academicAnswer(combined,'Federalism',mode:'essay');expect(answer,contains('Coverage: 6/6'));expect(answer,isNot(contains('SECRET')));expect(answer,contains('no independent thesis or verdict was inferred'));});
 test('Source labels do not establish truth',(){final rows=AcademicDocumentIndexR214.lectureStatements(notes,'Federalism','claim_review',{'allowed'},courseId:'allowed');final answer=AcademicDocumentIndexR214.academicAnswer(rows,'Federalism',mode:'claim_review');expect(answer,contains('Coverage: 5/5'));expect(answer,contains('not proof of truth'));expect(answer,isNot(contains('SECRET')));});
 test('Missing facets are disclosed',(){final rows=AcademicDocumentIndexR214.lectureStatements(notes,'Federalism','essay',{'allowed'},courseId:'allowed');final answer=AcademicDocumentIndexR214.academicAnswer(rows.where((r)=>r['facet']!='evidence').toList(),'Federalism',mode:'essay');expect(answer,contains('Coverage: 5/6'));expect(answer,contains('A defensible conclusion is not established'));});
}
