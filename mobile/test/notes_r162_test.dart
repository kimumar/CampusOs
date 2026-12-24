import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/lesson_notes_storage.dart';
import 'package:campusos_mobile/services/chat_vault_r161.dart';
void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(()=>FlutterSecureStorage.setMockInitialValues({}));
  test('explicit independent notes preserve course and reject changed account',()async{
    final dir=await Directory.systemTemp.createTemp('cw-notes-');Hive.init(dir.path);
    const a='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',b='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
    try{
      AccountScope.activate(a);await LessonNotesStorage.initialize();
      final id=await LessonNotesStorage.save(title:'Campus AI: Study',text:'Independent academic response',courseId:'ENG101',courseName:'Engineering');
      var chat=ChatHistoryR161.create(ChatHistoryR161.empty(a),b,'Study',0);chat=ChatHistoryR161.remove(chat,b);
      expect(ChatHistoryR161.chats(chat),isEmpty);expect(LessonNotesStorage.all().single['id'],id);expect(LessonNotesStorage.all().single['course_id'],'ENG101');
      await expectLater(LessonNotesStorage.save(title:'Denied',text:'Do not save',beforeWrite:()=>AccountScope.activate(b)),throwsStateError);
      expect(LessonNotesStorage.all(),isEmpty);AccountScope.activate(a);expect(LessonNotesStorage.all().length,1);
    }finally{AccountScope.clear();await Hive.close();await dir.delete(recursive:true);}
  });
}
