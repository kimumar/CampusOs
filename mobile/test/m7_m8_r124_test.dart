import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/backup_merge_r124.dart';
import 'package:campusos_mobile/services/manual_backup051.dart';

void main(){
  final now=DateTime(2026,12,10,12);
  test('check-in union rejects malformed and future evidence',(){
    final r=BackupMergeR124.propose('campus_check_ins_v1','check_in_days',['2026-12-08'],['2026-12-08','2026-12-09'],now)!;
    expect(r.value,['2026-12-08','2026-12-09']);expect(r.additions,['2026-12-09']);
    expect(BackupMergeR124.propose('campus_check_ins_v1','check_in_days',[],['2026-12-32'],now),isNull);
    expect(BackupMergeR124.propose('campus_check_ins_v1','check_in_days',[],['2026-12-11'],now),isNull);
  });
  test('bank conflicts retain device record and add reviewed new identity',(){
    final a={'interval':2,'rating':'Good','reviewed_at':'2026-12-08T12:00:00','due':'2026-12-10T12:00:00'};
    final p=BackupMergeR124.propose('campus_academic_m02_v1','m02::bank',{'x':a},{'x':{...a,'rating':'Hard'},'y':a,'z':{...a,'interval':0}},now)!;
    expect(p.value,{'x':a,'y':a});expect(p.additions.length,1);expect(p.conflicts.length,2);
  });
  test('practice duplicate and invalid records do not enter history',(){
    final row={'id':'x','created_at':'2026-12-09T12:00:00','total':1,'correct':1,'results':[{'question_id':'institutional:1','course_id':'local','topic':'topic','correct':true}]};
    final p=BackupMergeR124.propose('campus_academic_m02_v1','m02::practice',{}, {'shared_attempts':[row,row,{...row,'id':'y','correct':0}]},now)!;
    expect((p.value as Map)['shared_attempts'],isEmpty);expect(p.additions,isEmpty);expect(p.conflicts.length,3);
  });
  test('missing malformed aggregate needs review instead of insertion',(){
    expect(ManualBackup051.missingNeedsReview('campus_check_ins_v1','check_in_days',['not-a-day']),isTrue);
    expect(ManualBackup051.missingNeedsReview('campus_academic_m02_v1','m02::practice',{'questions':[{'id':'bad'}]}),isTrue);
    expect(ManualBackup051.missingNeedsReview('campus_check_ins_v1','check_in_days',['2020-01-01']),isFalse);
  });
  test('explicit restore checks snapshot and retains active plan',() async{
    final folder=await Directory.systemTemp.createTemp('cw-r124');Hive.init(folder.path);
    const account='11111111-1111-1111-1111-111111111111',pass='synthetic passphrase 123';AccountScope.activate(account);
    try{
      final box=await Hive.openBox<dynamic>('campus_check_ins_v1');final key='$account::check_in_days';
      await box.put(key,['2020-01-01']);
      final bytes=await ManualBackup051.seal({'account':account,'boxes':{'campus_check_ins_v1':{key:['2020-01-02']}}},pass);
      final first=await ManualBackup051.preview(bytes,pass);expect(first.conflicts.single.proposal!.additions.length,1);
      await box.put(key,['2020-01-03']);await expectLater(ManualBackup051.restore(bytes,pass,approved:first.conflicts),throwsStateError);
      final second=await ManualBackup051.preview(bytes,pass);expect(await ManualBackup051.restore(bytes,pass,approved:second.conflicts),1);expect(box.get(key),['2020-01-02','2020-01-03']);
      final witness=await Hive.openBox<dynamic>('campus_metadata_sync_r98');expect(ManualBackup051.requiresReview(witness,account,'campus_academic_m02_v1','$account::m02::exam'),isTrue);
      await witness.put('$account::brain_witness_r119::bank',{'revision':1});expect(ManualBackup051.requiresReview(witness,account,'campus_academic_m02_v1','$account::m02::bank'),isTrue);
    }finally{AccountScope.clear();await Hive.close();await folder.delete(recursive:true);}
  },timeout:const Timeout(Duration(minutes:2)));
}
