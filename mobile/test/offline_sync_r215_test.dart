import 'dart:io';
import 'dart:typed_data';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/profile_storage.dart';
import 'package:campusos_mobile/services/lesson_notes_storage.dart';
import 'package:campusos_mobile/services/manual_backup051.dart';
void main(){
 TestWidgetsFlutterBinding.ensureInitialized();
 const a='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',b='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
 late Directory dir;
 setUp(()async{FlutterSecureStorage.setMockInitialValues({});dir=await Directory.systemTemp.createTemp('cw-sync215-');Hive.init(dir.path);AccountScope.activate(a);});
 tearDown(()async{AccountScope.clear();await Hive.close();await dir.delete(recursive:true);});
 test('progress sharing defaults off, is account scoped, durable, monotonic',()async{
  await ProfileStorage.initialize();expect(ProfileStorage.progressSyncConsentR215(a),0);
  await ProfileStorage.setProgressSyncConsentR215(a,true);final enabled=ProfileStorage.progressSyncConsentR215(a);expect(enabled,1);
  await ProfileStorage.setProgressSyncConsentR215(a,true);expect(ProfileStorage.progressSyncConsentR215(a),enabled);
  AccountScope.activate(b);expect(ProfileStorage.progressSyncConsentR215(b),0);expect(()=>ProfileStorage.progressSyncConsentR215(a),throwsStateError);
  AccountScope.activate(a);await ProfileStorage.setProgressSyncConsentR215(a,false);expect(ProfileStorage.progressSyncConsentR215(a),2);
  await ProfileStorage.setProgressSyncConsentR215(a,true);expect(ProfileStorage.progressSyncConsentR215(a),3);await Hive.close();await ProfileStorage.initialize();expect(ProfileStorage.progressSyncConsentR215(a),3);
 });
 test('offline library, stale classification and deletion witness prevents restored material',()async{
  final box=await LessonNotesStorage.openMaterials();void guard(){}final key=await LessonNotesStorage.addMaterial('Lecture.pdf',true,Uint8List.fromList('%PDF-1.4\nsynthetic'.codeUnits),guard:guard);
  await LessonNotesStorage.classifyMaterial(key,expectedRevision:1,academic:true,courseId:'PHY101',guard:guard);
  await LessonNotesStorage.prepareMaterial(key,2,'Momentum equals mass times velocity.',guard:guard);
  final saved=Map<dynamic,dynamic>.from(box.get(key) as Map),g=AccountScope.generation;
  expect(LessonNotesStorage.materialExcerpts(box,a,g,query:'momentum'),isNotEmpty);
  await expectLater(LessonNotesStorage.classifyMaterial(key,expectedRevision:2,academic:false,courseId:'',guard:guard),throwsStateError);
  await LessonNotesStorage.classifyMaterial(key,expectedRevision:3,academic:false,courseId:'',guard:guard);expect(LessonNotesStorage.materialExcerpts(box,a,g,query:'momentum'),isEmpty);
  await LessonNotesStorage.deleteMaterial(key,guard:guard);expect(box.containsKey(key),isFalse);
  // Simulate the pre-purge state after interrupted deletion or stale legacy data.
  await box.put(key,saved);await box.flush();expect(LessonNotesStorage.materialVisible(key),isFalse);expect(LessonNotesStorage.currentMaterial(box,a,g,key,3),isFalse);expect(LessonNotesStorage.materialExcerpts(box,a,g,query:'momentum'),isEmpty);
  await box.close();final reopened=await LessonNotesStorage.openMaterials();expect(reopened.containsKey(key),isFalse);
  AccountScope.activate(b);expect(LessonNotesStorage.materialExcerpts(reopened,b,AccountScope.generation,query:'momentum'),isEmpty);
 });
 test('manual backup rejects document-shaped content even in an eligible box',()async{
  final payload=<String,dynamic>{'account':a,'boxes':{'campus_lesson_notes_v1':{'$a::lesson_note::n':{'id':'n','title':'Injected','text':'private','prepared_hash':'hash'}}}};
  final bytes=await ManualBackup051.seal(payload,'synthetic passphrase 123');await expectLater(ManualBackup051.preview(bytes,'synthetic passphrase 123'),throwsFormatException);
 });
}
