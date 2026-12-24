import 'dart:io';
import 'package:flutter/services.dart';
import 'package:campusos_mobile/models/lecture_session.dart';
import 'package:campusos_mobile/services/lecture_storage.dart';
import 'package:campusos_mobile/services/course_storage.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/academic_task_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_actions_m36b.dart';
void main(){
 TestWidgetsFlutterBinding.ensureInitialized();
 final a={'kind':'task_complete','title':'Mechanics'};
 final row={'id':'a','title':'Mechanics','done':false,'updated_at':'2026-12-13T10:00:00Z'};
 test('bounded typed descriptors, reject arbitrary writes',(){expect(AcademicActionsM36B.validate(a),a);expect(()=>AcademicActionsM36B.validate({...a,'extra':true}),throwsFormatException);expect(()=>AcademicActionsM36B.validate({'kind':'delete_all'}),throwsFormatException);});
 test('exact unique task, tombstone and revision witness',(){expect(AcademicActionsM36B.task(a,[row])!['id'],'a');expect(AcademicActionsM36B.task(a,[row,{...row,'id':'b'}]),isNull);expect(AcademicActionsM36B.task(a,[{...row,'deleted':true}]),isNull);expect(AcademicActionsM36B.same(row,{...row,'done':true}),isFalse);});
 test('monotonic revision even after clock rollback',(){final old=row['updated_at'] as String;expect(AcademicActionsM36B.nextRevision(old,DateTime.utc(2026,12,12)).isAfter(DateTime.parse(old)),isTrue);});
 test('financial and malformed action payloads fail closed',(){for(final bad in [{'kind':'payment','amount_kobo':30000},{'kind':'withdrawal','amount_kobo':30000},{...a,'confirmed':true},{...a,'amount_kobo':30000},{'kind':'lecture_move','code':'PHY101','day':1,'old_day':2,'start_minute':120,'end_minute':60}]){expect(()=>AcademicActionsM36B.validate(bad),throwsFormatException);}});
 test('local action requires exact reviewed record and current authority; replay denied',()async{
  final folder=await Directory.systemTemp.createTemp('cw-m45a-actions');Hive.init(folder.path);
  const account='11111111-1111-1111-1111-111111111111';
  AccountScope.activate(account);
  try{
   await AcademicTaskStorage.initialize();
   await AcademicTaskStorage.save(id:'fixture',title:'Mechanics',kind:'assignment',dueAt:DateTime.utc(2026,12,20));
   final shown=AcademicTaskStorage.all().single,generation=AccountScope.generation;
   var permitted=true;
   void guard(){if(!permitted||AccountScope.generation!=generation||AccountScope.id!=account)throw StateError('Action access changed');}
   await expectLater(AcademicTaskStorage.applyConfirmedAction(shown,a,confirmed:false,guard:guard),throwsStateError);
   permitted=false;
   await expectLater(AcademicTaskStorage.applyConfirmedAction(shown,a,confirmed:true,guard:guard),throwsStateError);
   expect(AcademicTaskStorage.all().single['done'],false);
   permitted=true;
   await AcademicTaskStorage.applyConfirmedAction(shown,a,confirmed:true,guard:guard);
   expect(AcademicTaskStorage.all().single['done'],true);
   await expectLater(AcademicTaskStorage.applyConfirmedAction(shown,a,confirmed:true,guard:guard),throwsStateError);
   AccountScope.clear();AccountScope.activate(account);
   await expectLater(AcademicTaskStorage.applyConfirmedAction(AcademicTaskStorage.all().single,a,confirmed:true,guard:guard),throwsStateError);
  }finally{AccountScope.clear();await Hive.close();await folder.delete(recursive:true);}
 });
 test('timetable mutation requires live authority, exact confirmation and no replay',()async{
  final folder=await Directory.systemTemp.createTemp('cw-m45a-lecture');Hive.init(folder.path);
  const account='11111111-1111-1111-1111-111111111111';AccountScope.activate(account);
  const channel=MethodChannel('plugins.flutter.io/path_provider');
  final messenger=TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  try{
   messenger.setMockMethodCallHandler(channel,(call) async {
    if(call.method=='getApplicationDocumentsDirectory')return folder.path;
    throw MissingPluginException('Unexpected path_provider call: ${call.method}');
   });
   await CourseStorage.initialize();await LectureStorage.initialize();
   final lecture=LectureSession(id:'fixture-lecture',courseId:'',manualCourseCode:'PHY101',day:1,startMinute:480,endMinute:540,venue:'',lecturer:'',createdAt:DateTime.utc(2026,12,14),updatedAt:DateTime.utc(2026,12,14));
   await LectureStorage.saveLecture(lecture);
   final shown=LectureStorage.getLectures().single,generation=AccountScope.generation;
   final action=<String,dynamic>{'kind':'lecture_move','code':'PHY101','old_day':1,'day':2,'start_minute':600,'end_minute':660};
   var online=true,permitted=true,authority=true;
   void guard()=>AcademicActionsM36B.requireMutationAuthority(online:online,feature:permitted,sameAccount:AccountScope.id==account,sameGeneration:AccountScope.generation==generation,sameAuthority:authority);
   Future<void> apply({bool confirmed=true})=>LectureStorage.applyConfirmedMove(shown,action,confirmed:confirmed,guard:guard);
   await expectLater(apply(confirmed:false),throwsStateError);
   online=false;await expectLater(apply(),throwsStateError);online=true;
   permitted=false;await expectLater(apply(),throwsStateError);permitted=true;
   authority=false;await expectLater(apply(),throwsStateError);authority=true;
   expect(LectureStorage.getLectures().single.day,1);
   await apply();expect(LectureStorage.getLectures().single.day,2);
   await expectLater(apply(),throwsStateError);
   AccountScope.clear();AccountScope.activate(account);
   await expectLater(apply(),throwsStateError);
   expect(LectureStorage.getLectures().single.day,2);
  }finally{messenger.setMockMethodCallHandler(channel,null);AccountScope.clear();await Hive.close();await folder.delete(recursive:true);}
 });

}
