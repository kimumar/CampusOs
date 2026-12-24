import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:campusos_mobile/services/session_storage_native.dart';

void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(()=>FlutterSecureStorage.setMockInitialValues({}));
  Future<void> seed() async {
    await SessionStorage.writeRefresh('old');
    await SessionStorage.writeVerifiedAccount({'id':'a'},refresh:'old',certificate:'premium',verifiedAt:DateTime.utc(2026,12,13));
  }
  test('offline challenge failure does not journal or remove premium witness',()async{
    await seed();await SessionStorage.rotationOperation('old');
    expect((await SessionStorage.readVerifiedAccount(refresh:'old'))?['certificate_digest'],isNotNull);
  });
  test('lost response retains Free witness and exact operation',()async{
    await seed();final op=await SessionStorage.rotationOperation('old');await SessionStorage.beginRotation('old',op);
    expect(await SessionStorage.rotationOperation('old'),op);
    expect((await SessionStorage.readVerifiedAccount(refresh:'old'))?['certificate_digest'],isNull);
    expect((await SessionStorage.readVerifiedAccount(refresh:'old'))?['account']['id'],'a');
  });
  test('interrupted successor write recovers only Free identity on either side',()async{
    await seed();final op=await SessionStorage.rotationOperation('old');await SessionStorage.beginRotation('old',op);
    await SessionStorage.prepareRotation('old','new',op);
    expect((await SessionStorage.readVerifiedAccount(refresh:'old'))?['account']['id'],'a');
    await SessionStorage.writeRefresh('new');
    expect((await SessionStorage.readVerifiedAccount(refresh:'new'))?['account']['id'],'a');
    expect((await SessionStorage.readVerifiedAccount(refresh:'new'))?['certificate_digest'],isNull);
    await SessionStorage.writeVerifiedAccount({'id':'a'},refresh:'new',certificate:null,verifiedAt:DateTime.utc(2026,12,13));await SessionStorage.clearRotation();
    expect((await SessionStorage.readVerifiedAccount(refresh:'new'))?['account']['id'],'a');
  });
  test('logout tombstone dominates pending and legacy witnesses',()async{
    await seed();final op=await SessionStorage.rotationOperation('old');await SessionStorage.beginRotation('old',op);
    await SessionStorage.clearVerifiedAccount();expect(await SessionStorage.readVerifiedAccount(refresh:'old'),isNull);
    await SessionStorage.clearRefresh();expect(await SessionStorage.readVerifiedAccount(refresh:'old'),isNull);
  });
}
