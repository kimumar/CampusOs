import 'dart:io';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/lesson_notes_storage.dart';
import 'package:campusos_mobile/services/academic_document_index_r214.dart';
import 'package:campusos_mobile/services/document_text_extractor.dart';
import 'package:campusos_mobile/services/document_image_bounds_r214.dart';
void main(){
 TestWidgetsFlutterBinding.ensureInitialized();
 const a='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',b='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
 late Directory dir;
 setUp(()async{FlutterSecureStorage.setMockInitialValues({});dir=await Directory.systemTemp.createTemp('cw-documents-');Hive.init(dir.path);AccountScope.activate(a);});
 tearDown(()async{AccountScope.clear();await Hive.close();await dir.delete(recursive:true);});
 test('private import, dedup, opt-in, page provenance, revoke and delete',()async{
  final pdf=Uint8List.fromList('%PDF-1.4\nsynthetic'.codeUnits),box=await LessonNotesStorage.openMaterials();
  void guard(){} final key=await LessonNotesStorage.addMaterial('Lecture.pdf',true,pdf,guard:guard),g=AccountScope.generation;
  expect(await LessonNotesStorage.addMaterial('duplicate.pdf',true,pdf,guard:guard),key);expect(LessonNotesStorage.materialExcerpts(box,a,g,query:'momentum'),isEmpty);
  await LessonNotesStorage.classifyMaterial(key,expectedRevision:1,academic:true,courseId:'PHY101',guard:guard);
  final extracted=DocumentTextExtractor.preparePages(['Introduction','Momentum equals mass times velocity.']);
  await LessonNotesStorage.prepareMaterial(key,2,extracted['text'] as String,pages:extracted['pages'] as List,guard:guard);
  final hit=LessonNotesStorage.materialExcerpts(box,a,g,query:'momentum',courseId:'PHY101').single;
  expect(hit['page'],2);expect(hit['text'],contains('Momentum'));expect(LessonNotesStorage.currentMaterial(box,a,g,key,3),isTrue);
  expect(LessonNotesStorage.materialExcerpts(box,a,g,query:'momentum',courseId:'PHY102'),isEmpty);
  AccountScope.activate(b);expect(LessonNotesStorage.currentMaterial(box,a,g,key,3),isFalse);expect(LessonNotesStorage.materialExcerpts(box,b,AccountScope.generation,query:'momentum'),isEmpty);
  AccountScope.activate(a);await LessonNotesStorage.classifyMaterial(key,expectedRevision:3,academic:false,courseId:'',guard:guard);
  expect(LessonNotesStorage.materialExcerpts(box,a,AccountScope.generation,query:'momentum'),isEmpty);expect(box.get(key)['text'],isNull);await expectLater(LessonNotesStorage.prepareMaterial(key,3,'Momentum',guard:guard),throwsStateError);await LessonNotesStorage.deleteMaterial(key,guard:guard);expect(box.containsKey(key),isFalse);
 });
 test('concurrent duplicate imports share one serial quota boundary',()async{
  final pdf=Uint8List.fromList('%PDF-1.4\nsynthetic concurrent'.codeUnits);
  void guard(){} final keys=await Future.wait([LessonNotesStorage.addMaterial('a.pdf',true,pdf,guard:guard),LessonNotesStorage.addMaterial('b.pdf',true,pdf,guard:guard)]);
  expect(keys[0],keys[1]);final box=await LessonNotesStorage.openMaterials();expect(box.keys.where((k)=>k is String&&k.startsWith('$a::')).length,1);
 });
 test('bounded offsets, corrupt index, explicit rebuild and unsupported pages',(){
  final source='${List.filled(35,'Background ').join()}Momentum is conserved.';
  final idx=AcademicDocumentIndexR214.build(source),hit=AcademicDocumentIndexR214.search(source,idx,'momentum').first;
  expect(hit['text'],source.substring(hit['start'] as int,hit['end'] as int));expect((hit['text'] as String).length,lessThanOrEqualTo(240));
  (idx['chunks'] as List).first['end']=999999;expect(AcademicDocumentIndexR214.search(source,idx,'momentum'),isEmpty);expect(AcademicDocumentIndexR214.search(source,AcademicDocumentIndexR214.build(source),'momentum'),isNotEmpty);
  expect(()=>DocumentTextExtractor.preparePages(['readable','']),throwsFormatException);expect(()=>AcademicDocumentIndexR214.build(List.filled(30001,'a').join()),throwsFormatException);
 });
 test('image header and decoded dimension bounds',(){
  final bytes=Uint8List(24);bytes.setRange(0,8,[137,80,78,71,13,10,26,10]);bytes.setRange(12,16,[73,72,68,82]);final d=ByteData.sublistView(bytes);d.setUint32(16,100);d.setUint32(20,100);expect(DocumentImageBoundsR214.validate(bytes),'png');d.setUint32(16,100000);expect(()=>DocumentImageBoundsR214.validate(bytes),throwsFormatException);
 });
 test('one consent-ready passage preserves revision, page and offsets and rejects full document',()async{
  final pdf=Uint8List.fromList('%PDF-1.4\nfixture216'.codeUnits),box=await LessonNotesStorage.openMaterials();void guard(){}
  final key=await LessonNotesStorage.addMaterial('Physics.pdf',true,pdf,guard:guard),g=AccountScope.generation;
  await LessonNotesStorage.classifyMaterial(key,expectedRevision:1,academic:true,courseId:'PHY101',guard:guard);
  const line='Momentum is conserved when the net external force is zero.';
  final extracted=DocumentTextExtractor.preparePages(['Introduction to waves.','$line Temperature measures thermal motion.']);
  await LessonNotesStorage.prepareMaterial(key,2,extracted['text'] as String,pages:extracted['pages'] as List,guard:guard);
  final hit=LessonNotesStorage.materialGenerationPassage(box,a,g,'momentum')!;
  expect(hit['text'],line);expect(hit['page'],2);expect(hit['revision'],3);expect(LessonNotesStorage.generationPassageCurrent(box,a,g,hit),isTrue);
  await LessonNotesStorage.classifyMaterial(key,expectedRevision:3,academic:false,courseId:'',guard:guard);
  expect(LessonNotesStorage.generationPassageCurrent(box,a,g,hit),isFalse);
  final index=AcademicDocumentIndexR214.build(line),single=AcademicDocumentIndexR214.search(line,index,'momentum').first;
  expect(AcademicDocumentIndexR214.generationPassage(line,single,'momentum'),isNull);
 });


 test('document witness protects original, title, prepared page map and exact Unicode location',()async{
  final pdf=Uint8List.fromList('%PDF-1.4\nfixture234'.codeUnits),box=await LessonNotesStorage.openMaterials();void guard(){}
  final key=await LessonNotesStorage.addMaterial('Grounding.pdf',true,pdf,guard:guard),g=AccountScope.generation;
  await LessonNotesStorage.classifyMaterial(key,expectedRevision:1,academic:true,courseId:'PHY101',guard:guard);
  final extracted=DocumentTextExtractor.preparePages(['Introduction to waves.','Momentum is conserved when the net external force is zero. Further context.']);
  await LessonNotesStorage.prepareMaterial(key,2,extracted['text'] as String,pages:extracted['pages'] as List,guard:guard);
  final hit=LessonNotesStorage.materialGenerationPassage(box,a,g,'momentum',allowedCourseIds:{'PHY101'})!;
  expect(hit['page'],2);expect(hit['prepared_sha256'],hasLength(64));expect(hit['original_sha256'],hasLength(64));expect(hit['passage_sha256'],hasLength(64));expect(LessonNotesStorage.generationPassageCurrent(box,a,g,hit),isTrue);
  for(final delta in [{'title':'forged'},{'original_sha256':'forged'},{'page_map_sha256':'forged'},{'prepared_sha256':'forged'},{'passage_sha256':'forged'}]){
    expect(LessonNotesStorage.generationPassageCurrent(box,a,g,{...hit,...delta}),isFalse);
  }
  expect(LessonNotesStorage.materialGenerationPassage(box,a,g,'momentum',allowedCourseIds:<String>{}),isNull);
  expect(AcademicDocumentIndexR214.evidenceLocation('😀 abc abc','abc',6),(start:7,end:10));
  expect(()=>AcademicDocumentIndexR214.evidenceLocation('😀 abc abc','abc',7),throwsFormatException);
  await LessonNotesStorage.deleteMaterial(key,guard:guard);expect(LessonNotesStorage.generationPassageCurrent(box,a,g,hit),isFalse);
 });
}
