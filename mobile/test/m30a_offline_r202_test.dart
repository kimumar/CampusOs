import 'dart:convert';
import 'package:cryptography/cryptography.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:campusos_mobile/services/trust052.dart';
import 'package:campusos_mobile/services/subscription055i.dart';
import 'package:campusos_mobile/services/session_storage_native.dart';

void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(()=>FlutterSecureStorage.setMockInitialValues({}));
  test('Free local identity has no duration or clock cutoff; premium is verified separately',(){
    final t=DateTime.utc(2026,12,13);
    expect(Subscription055i.freeOfflineCurrent(t,t.subtract(const Duration(seconds:1))),isTrue);
    expect(Subscription055i.freeOfflineCurrent(t,t.add(const Duration(hours:23,minutes:59))),isTrue);
    expect(Subscription055i.freeOfflineCurrent(t,t.add(const Duration(hours:24))),isTrue);
    expect(Subscription055i.freeOfflineCurrent(t,t.add(const Duration(days:365))),isTrue);
    expect(Subscription055i.freeOfflineCurrent(null,t),isFalse);
  });
  test('secure snapshot witness rejects older record and tombstone',()async{
    const store=FlutterSecureStorage();
    await SessionStorage.writeRefresh('synthetic-refresh');
    await SessionStorage.writeVerifiedAccount({'id':'a'},refresh:'synthetic-refresh',certificate:'old',verifiedAt:DateTime.now());
    final old=await store.read(key:'campusos_offline_bound_r204');
    expect(await SessionStorage.readVerifiedAccount(),isNotNull);
    await SessionStorage.writeVerifiedAccount({'id':'a'},refresh:'synthetic-new',certificate:null,verifiedAt:DateTime.now());
    await store.write(key:'campusos_offline_account',value:old);
    expect((await SessionStorage.readVerifiedAccount())?['certificate_digest'],isNull);
    await store.write(key:'campusos_offline_bound_r204',value:'invalid');
    expect(await SessionStorage.readVerifiedAccount(),isNull);
    await SessionStorage.clearRefresh();
    expect(await SessionStorage.readVerifiedAccount(),isNull);
  });
  test('pinned signature, version, scope, device and time',()async{
    final ed=Ed25519();final pair=await ed.newKeyPairFromSeed(List<int>.generate(32,(i)=>i));
    final now=DateTime.now().millisecondsSinceEpoch~/1000;
    final device=await CampusTrust.deviceId();
    Future<String> sign({int version=2,String account='a',String? dev,int? end})async{
      final raw=utf8.encode(jsonEncode({'account':account,'device_key_id':dev??device,'entitlement_version':version,'expires_at':end??now+3600,'issued_at':now-1,'key_id':'m30a-test','scope':['academics']}));
      return '${CampusTrust.b64(raw)}.${CampusTrust.b64((await ed.sign(raw,keyPair:pair)).bytes)}';
    }
    final old=await sign();expect(await CampusTrust.verify(old,'a',expectedVersion:2),isNotNull);
    expect(await CampusTrust.verify(old,'b'),isNull);
    expect(await CampusTrust.verify(old,'a',requiredScope:'premium'),isNull);
    expect(await CampusTrust.verify(await sign(dev:'wrong'),'a'),isNull);
    expect(await CampusTrust.verify(await sign(end:now),'a'),isNull);
    expect(await CampusTrust.verify(await sign(version:3),'a',expectedVersion:3),isNotNull);
    expect(await CampusTrust.verify(old,'a'),isNull);
  });
}
