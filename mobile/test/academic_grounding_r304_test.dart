import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
void main(){
 test('exact repeated statements retain citation witnesses, not consensus',(){
  const q='Momentum is mass times velocity.';
  Map<String,dynamic> row(String name,String text)=>{'title':name,'text':text,'page':0,'start':0,'end':text.length,'revision':3,'course_id':'c1','passage_sha256':AcademicDocumentIndexR214.digest(text),'prepared_sha256':AcademicDocumentIndexR214.digest(text)};
  final out=AcademicDocumentIndexR214.academicAnswer([row('A',q),row('B',q)],'Momentum');
  expect(out.split(q).length,2);expect(out,contains('not independent corroboration'));expect(out,contains('A · course'));expect(out,contains('B · course'));
  final conflict=AcademicDocumentIndexR214.academicAnswer([row('A',q),row('B','Momentum is Mass times velocity.')],'Momentum');expect(conflict,contains('Multiple distinct statements'));
 });
}
