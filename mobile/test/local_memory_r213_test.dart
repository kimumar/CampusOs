import 'dart:io';
import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/lesson_notes_storage.dart';
import 'package:campusos_mobile/services/private_recovery_r123.dart';
import 'package:campusos_mobile/services/chat_vault_r161.dart';
void main(){
 TestWidgetsFlutterBinding.ensureInitialized();
 const a='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',b='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
 late Directory dir;
 setUp(()async{FlutterSecureStorage.setMockInitialValues({});dir=await Directory.systemTemp.createTemp('cw-memory-');Hive.init(dir.path);AccountScope.activate(a);});
 tearDown(()async{AccountScope.clear();await Hive.close();await dir.delete(recursive:true);});
 test('verified migration retains both accounts and encrypts existing library',()async{
  final old=await Hive.openBox<dynamic>(LessonNotesStorage.boxName);
  final row={'id':'n','title':'Study','text':'unique-plaintext-study-marker','updated_at':'2026-01-01T00:00:00Z'};
  await old.put('$a::lesson_note::n',row);await old.put('$b::lesson_note::n',{...row,'text':'other account'});
  final materials=await Hive.openBox<dynamic>(LessonNotesStorage.materialsBoxName);
  await materials.put('$a::m',{'name':'Course','text':'unique-material-marker','bytes':[1,2,3]});
  await LessonNotesStorage.initialize();final library=await LessonNotesStorage.openMaterials();
  expect(await Hive.boxExists(LessonNotesStorage.boxName),isFalse);expect(await Hive.boxExists(LessonNotesStorage.materialsBoxName),isFalse);
  expect(LessonNotesStorage.all().single['text'],row['text']);expect(library.get('$a::m')['text'],'unique-material-marker');expect(LessonNotesStorage.materialExcerpts(library,a,AccountScope.generation,query:'material'),isEmpty);
  final notes=await LessonNotesStorage.openForBackup();await notes.flush();await library.flush();
  for(final f in dir.listSync().whereType<File>().where((f)=>f.path.endsWith('.hive'))){final raw=latin1.decode(await f.readAsBytes());expect(raw, isNot(contains('unique-plaintext-study-marker')));expect(raw,isNot(contains('unique-material-marker')));}
  AccountScope.activate(b);expect(LessonNotesStorage.all().single['text'],'other account');expect(LessonNotesStorage.materialExcerpts(library,b,AccountScope.generation),isEmpty);
 });
 test('explicit deletion prevents old recovery and hides text',()async{
  final id=await LessonNotesStorage.save(title:'Study',text:'Physics momentum');final old=LessonNotesStorage.all().single;
  await LessonNotesStorage.remove(id);expect(LessonNotesStorage.all(),isEmpty);
  await expectLater(LessonNotesStorage.mergeFromCloud(old),throwsStateError);
  final box=await LessonNotesStorage.openForBackup();expect(PrivateRecoveryR123.deleted(box.get('$a::lesson_note::$id')),isTrue);
 });
 test('missing key does not replace encrypted data',()async{
  await LessonNotesStorage.save(title:'Study',text:'Keep this');await Hive.close();await const FlutterSecureStorage().delete(key:'cw.notes.encryption.r213');
  await expectLater(LessonNotesStorage.initialize(),throwsStateError);expect(await Hive.boxExists(LessonNotesStorage.encryptedBoxName),isTrue);
 });
 test('divergent interrupted migration preserves both records',()async{
  final old=await Hive.openBox<dynamic>(LessonNotesStorage.boxName);await old.put('k',{'text':'old'});
  final key=Hive.generateSecureKey();final next=await Hive.openBox<dynamic>(LessonNotesStorage.encryptedBoxName,encryptionCipher:HiveAesCipher(key));await next.put('k',{'text':'different'});
  await expectLater(LessonNotesStorage.migrate(old,next,key),throwsStateError);expect(old.get('k')['text'],'old');expect(next.get('k')['text'],'different');
 });
 test('recall is bounded and account-scoped',()async{
  final state=ChatHistoryR161.empty(a);final notes=[{'title':'Physics','text':'Momentum is mass times velocity'}];
  expect(ChatHistoryR161.recall(state,a,'momentum',notes:notes),isNotEmpty);
  expect(()=>ChatHistoryR161.recall(state,b,'momentum',notes:notes),throwsA(anything));
 });
}
