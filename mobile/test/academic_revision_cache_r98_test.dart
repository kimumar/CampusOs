import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/academic_revision_cache_r98.dart';
void main() {
  test('exact revision, account isolation and returned mutation isolation', () {
    AccountScope.activate('00000000-0000-0000-0000-000000000001');
    var calls=0;
    Map<String,dynamic> value(int rev)=>AcademicRevisionCacheR98.memo('test',[rev],(){calls++;return <String,dynamic>{'count':calls};},AcademicRevisionCacheR98.cloneMap);
    value(1)['count']=999;
    expect(value(1)['count'],1);
    expect(value(2)['count'],2);
    AccountScope.activate('00000000-0000-0000-0000-000000000002');
    expect(value(1)['count'],3);
    AccountScope.clear();
    expect(value(1)['count'],4);
  });
}
