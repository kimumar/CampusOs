import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/academic_revision_cache_r98.dart';
import 'package:campusos_mobile/services/academic_retention_r99.dart';
void main(){
  setUp(()=>AccountScope.activate('00000000-0000-0000-0000-000000000001'));
  tearDown(AccountScope.clear);
  test('typed encoding, oversized input bypass and typed output isolation',(){
    var calls=0;
    Map<String,dynamic> read(Object? input)=>AcademicRevisionCacheR98.memo('typed',[input],(){calls++;return {'values':<int>[calls]};},AcademicRevisionCacheR98.cloneMap);
    (read(1)['values'] as List<int>)[0]=900;
    expect(read(1)['values'],[1]);expect(read('1')['values'],[2]);expect(read(true)['values'],[3]);
    final large=List.filled(150000,'x').join();read(large);read(large);expect(calls,5);
  });
  test('retention cache invalidates at observation boundary',(){
    final a=[<String,dynamic>{'created_at':'2026-12-10T10:00:00Z','results':[{'question_id':'q','course_id':'c','topic':'t','correct':true}]}];
    expect(AcademicRetentionR99.fit(a,DateTime.utc(2026,12,10,9,59))['distinct_questions'],0);
    final model=AcademicRetentionR99.fit(a,DateTime.utc(2026,12,10,10));expect(model['distinct_questions'],1);
    model['distinct_questions']=999;
    expect(AcademicRetentionR99.fit(a,DateTime.utc(2026,12,10,10,1))['distinct_questions'],1);
  });
}
