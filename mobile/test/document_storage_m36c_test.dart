import 'dart:io';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/lesson_notes_storage.dart';
import 'package:campusos_mobile/services/document_storage_budget_m36a.dart';
void main(){
 TestWidgetsFlutterBinding.ensureInitialized();
 const a='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',b='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
 test('exact thresholds by count and bytes',(){
  const cap=DocumentStorageBudgetM36A.maxBytes;final low=(cap*80+99)~/100,high=(cap*95+99)~/100;
  expect(DocumentStorageBudgetM36A.warningLevel(low-1,399),0);expect(DocumentStorageBudgetM36A.warningLevel(low,0),80);expect(DocumentStorageBudgetM36A.warningLevel(high,0),95);expect(DocumentStorageBudgetM36A.warningLevel(0,400),80);expect(DocumentStorageBudgetM36A.warningLevel(0,475),95);expect(DocumentStorageBudgetM36A.availableBytes(cap+1),0);expect(DocumentStorageBudgetM36A.availableDocuments(501),0);
 });
 test('one vault reports managed bytes, exact duplicate and account scope',()async{
  FlutterSecureStorage.setMockInitialValues({});final dir=await Directory.systemTemp.createTemp('cw-m36c-');Hive.init(dir.path);AccountScope.activate(a);
  try{final box=await LessonNotesStorage.openMaterials();final g=AccountScope.generation;final bytes=Uint8List.fromList('%PDF-1.4\nsynthetic'.codeUnits);void guard(){}var duplicate=false;
   final key=await LessonNotesStorage.addMaterial('Lecture.pdf',true,bytes,guard:guard);final usage=LessonNotesStorage.materialUsage(box,a,g);expect(usage.count,1);expect(usage.bytes,usage.sizes[key]);expect(usage.bytes,greaterThan(bytes.length));
   expect(await LessonNotesStorage.addMaterial('Duplicate.pdf',true,bytes,guard:guard,onDuplicate:()=>duplicate=true),key);expect(duplicate,isTrue);expect(LessonNotesStorage.materialUsage(box,a,g).bytes,usage.bytes);
   AccountScope.activate(b);expect(()=>LessonNotesStorage.materialUsage(box,a,g),throwsStateError);expect(LessonNotesStorage.materialUsage(box,b,AccountScope.generation).count,0);
  }finally{AccountScope.clear();await Hive.close();await dir.delete(recursive:true);}
 });
}
