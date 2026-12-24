import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/academic_task_storage.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  test('notice import is account-scoped, idempotent and preserves tombstones', () async {
    final folder=await Directory.systemTemp.createTemp('cw-import-test');
    const first='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';
    const second='bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb';
    try {
      Hive.init(folder.path);
      AccountScope.activate(first);
      await AcademicTaskStorage.initialize();
      final due=DateTime.utc(2027,1,1);
      Future<bool> add(String account,String title)=>AcademicTaskStorage.importNotice(account:account,noticeId:12,title:title,kind:'assignment',dueAt:due,details:'Synthetic notice',courseCode:'ENG101');
      expect(await add(first,'Original'),isTrue);
      expect(await add(first,'Changed'),isFalse);
      expect(AcademicTaskStorage.all().single['title'],'Original');
      expect(AcademicTaskStorage.all().single['course_code'],'ENG101');
      await AcademicTaskStorage.archive('connect_task_12');
      expect(await add(first,'Archived'),isFalse);
      expect(AcademicTaskStorage.all(),isEmpty);
      AccountScope.activate(second);
      await expectLater(add(first,'Wrong account'),throwsStateError);
      expect(await add(second,'Second account'),isTrue);
      expect(AcademicTaskStorage.all().single['title'],'Second account');
    } finally {
      AccountScope.clear();
      await Hive.close();
      await folder.delete(recursive:true);
    }
  });
}
