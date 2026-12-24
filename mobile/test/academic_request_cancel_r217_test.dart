import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:campusos_mobile/services/auth_api.dart';

class TrackingClient extends http.BaseClient {
  int closes=0;
  @override Future<http.StreamedResponse> send(http.BaseRequest request) => throw StateError('No network in this test');
  @override void close(){closes++;}
}
void main(){
  test('cancel closes only its own client and rejects future attachment',(){
    final a=AcademicRequestCancellation(), first=TrackingClient(), second=TrackingClient();
    a.attach(first);a.cancel();
    expect(first.closes,1);expect(second.closes,0);expect(a.check,throwsStateError);
    expect(()=>a.attach(second),throwsStateError);expect(second.closes,0);
  });
  test('detached completed client is not cancelled and cannot reopen cancelled handle',(){
    final a=AcademicRequestCancellation(), client=TrackingClient();
    a.attach(client);a.detach(client);a.cancel();expect(client.closes,0);expect(a.check,throwsStateError);
  });
}
