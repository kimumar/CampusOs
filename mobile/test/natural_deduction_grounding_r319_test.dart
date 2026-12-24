import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_numeric_r211.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
void main(){
  final fixtures=jsonDecode(File('../scripts/fixtures/natural_deduction_r319.json').readAsStringSync()) as List;
  for(final item in fixtures){test('natural deduction ${item['q']}',(){final q=item['q'] as String;final r=AcademicNumericR211.naturalDeduction(q);expect(r?['status'],item['status']);if(r!=null)expect(LogicalRouteM50A.resolve(q,null)!.single['text'],r['message']);});}
  test('older authorized notes beyond first 100 are searched',(){
    Map<String,dynamic> note(int i,String text,String course)=>{'id':'n$i','title':'Lecture $i','text':text,'course_id':course,'updated_at':'2026-12-01T00:00:00Z'};
    final notes=[for(var i=0;i<499;i++)note(i,'Unrelated note.','c1'),note(499,'Momentum is mass times velocity.','c1')];
    final rows=AcademicDocumentIndexR214.lectureStatements(notes,'Momentum','define',{'c1'});
    expect(rows.single['document_key'],'n499');expect(rows.single['prepared_sha256'],AcademicDocumentIndexR214.digest(notes.last['text'] as String));
    expect(AcademicDocumentIndexR214.lectureStatements(notes,'Momentum','define',{'c2'}),isEmpty);
  });
}
