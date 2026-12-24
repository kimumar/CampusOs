import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/core/release_notice_r18.dart';
void main() {
  test('release notice validates exact listing and server/build agreement', () {
    final data = <String,dynamic>{'minimum_build':2,'recommended_build':3,'update_url':ReleaseNotice.listing,'update_state':'required'};
    expect(ReleaseNotice.notice(data,1),'required');
    expect(ReleaseNotice.notice(data,2),isNull);
    expect(ReleaseNotice.notice({...data,'update_state':'recommended'},2),'recommended');
    expect(ReleaseNotice.notice({...data,'update_url':'https://example.com'},1),isNull);
    expect(ReleaseNotice.notice({...data,'minimum_build':'2'},1),isNull);
    expect(ReleaseNotice.notice({...data,'update_state':'current'},3),isNull);
  });
}
