import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/logical_route_m50a.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
import 'package:campusos_mobile/services/academic_knowledge_r299.dart';
void main(){
 const q='compare federalism vs sovereignty from my notes for POL 201';
 test('same scope paired review and bounded contextual continuation',(){
  final p=LogicalRouteM50A.resolve(q,null)!.single;expect(p['topics'],['federalism','sovereignty']);expect(p['course_code'],'POL 201');
  final old=<String,dynamic>{'question':q,'generated':false,'premium':false,'answer':'FORGED'};
  final f=LogicalRouteM50A.resolve('compare their applications',old)!.single;expect(f['answer_mode'],'applications');expect(f['course_code'],'POL 201');expect(f.toString(),isNot(contains('FORGED')));
  expect(LogicalRouteM50A.resolve('compare their evidence',{...old,'generated':true}),isNull);
  expect(LogicalRouteM50A.resolve('compare federalism vs federalism from my notes',null),isNull);
  final mixed=LogicalRouteM50A.localConceptSteps(LogicalRouteM50A.resolve('$q; calculate 2+2; define formative assessment',null)!,AcademicKnowledgeR299.lookup);
  expect(mixed.map((s)=>s['kind']).toList(),['document','numeric','knowledge']);expect(mixed.last['text'],contains('Not independently reviewed'));expect(LogicalRouteM50A.generationResidual(mixed),isNull);expect(LogicalRouteM50A.sourceResidual(mixed),isNull);
 });
 test('paired source display retains separate witnessed exact statements, missing sides and scope limits',(){
  Map<String,dynamic> row(String title,String text)=>{'title':title,'text':text,'page':0,'start':0,'end':text.length,'revision':3,'course_id':'c1','passage_sha256':AcademicDocumentIndexR214.digest(text),'prepared_sha256':AcademicDocumentIndexR214.digest(text)};
  final a=row('Constitution','Federalism is a division of constitutional powers.'),b=row('Theory','Sovereignty means supreme political authority.');
  final out=AcademicDocumentIndexR214.compareAcademicSources(['Federalism','Sovereignty'],[[a],[b]],'define');expect(out,contains(a['text']));expect(out,contains(b['text']));expect(out,contains(a['passage_sha256']));expect(out,contains(b['passage_sha256']));expect(out,contains('Neither agreement nor a causal link'));
  final missing=AcademicDocumentIndexR214.compareAcademicSources(['Federalism','Sovereignty'],[[a],[{...b,'passage_sha256':'bad'}]],'define');expect(missing,contains('At least one topic lacks eligible evidence'));expect(missing,isNot(contains(b['text'])));
 });
}
