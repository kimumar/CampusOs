import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
  final fixtures=jsonDecode(File('../scripts/fixtures/categorical_r318.json').readAsStringSync()) as List;
  for(final item in fixtures){test('categorical ${item['q']}',(){final q=item['q'] as String;final r=AcademicNumericR211.categoricalQuestion(q)!;expect(r['status'],item['status']);expect(LogicalRouteM50A.resolve(q,null)!.single['text'],r['message']);});}
  test('lecture evidence course isolation and hashes',(){final note=<String,dynamic>{'id':'n1','title':'Lecture 2','text':'Momentum is mass times velocity.','course_id':'c1','updated_at':'2026-12-01T00:00:00Z'};final denied={...note,'id':'n2','course_id':'c2','text':'Momentum is secret.'};final rows=AcademicDocumentIndexR214.lectureStatements([note,denied],'Momentum','define',{'c1'});expect(rows.length,1);expect(rows.single['source_kind'],'lecture_note');expect(rows.single['passage_sha256'],AcademicDocumentIndexR214.digest(note['text'] as String));expect(AcademicDocumentIndexR214.lectureStatements([note,denied],'Momentum','define',{'c1'},courseId:'c2'),isEmpty);});
}
