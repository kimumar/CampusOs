import 'dart:convert';
import 'package:cryptography/cryptography.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:campusos_mobile/services/trust052.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_offline_pack_r99.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/auth_api.dart';
void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  test('verified payload must match exact account and device',(){
    final payload={'account':'a','device_key_id':'d'};
    expect(AcademicOfflinePackR99.matchesIdentity(payload,'a','d'),isTrue);
    expect(AcademicOfflinePackR99.matchesIdentity(payload,'b','d'),isFalse);
    expect(AcademicOfflinePackR99.matchesIdentity(payload,'a','e'),isFalse);
    expect(AcademicOfflinePackR99.matchesIdentity({},'a','d'),isFalse);
  });
  test('replay is not a new debit and requires all original grants',(){
    final spent={'op':1};final evidence={'op':['grant']};
    expect(AcademicOfflinePackR99.replayAllowed(spent,evidence,'op',1,['grant']),isTrue);
    expect(AcademicOfflinePackR99.replayAllowed(spent,evidence,'op',2,['grant']),isFalse);
    expect(AcademicOfflinePackR99.replayAllowed(spent,evidence,'op',1,['different']),isFalse);
    expect(AcademicOfflinePackR99.replayAllowed(spent,{},'op',1,['grant']),isFalse);
    expect(AcademicOfflinePackR99.replayAllowed(spent,{'op':['grant','grant']},'op',1,['grant']),isFalse);
    expect(AcademicOfflinePackR99.replayAllowed(spent,evidence,'other',1,['grant']),isFalse);
  });
  // Mandatory targeted staging run with fixture-only dart-defines documented in handoff.
  // The fixture seed exists only in this test; never pin its public key in a release.
  test('signed quota certificate rejects wrong account, device, tampering and stale version',()async{
    expect(CampusTrust.keyId,'m44c-test-only');
    expect(CampusTrust.nativeKey,isFalse);
    FlutterSecureStorage.setMockInitialValues({});
    final ed=Ed25519();final signing=await ed.newKeyPairFromSeed(List<int>.filled(32,42));
    final device=await CampusTrust.deviceId();
    final now=DateTime.now().toUtc().millisecondsSinceEpoch~/1000;
    Future<String> issue(String account,String target,int version,{int? expiry})async{
      final scope=['quota:ai_core','quota-id:fixture','quota-policy:1','quota-tier:free','quota-units:1','quota-window:fixture']..sort();
      final bytes=utf8.encode(jsonEncode({'account':account,'device_key_id':target,'scope':scope,'issued_at':now-120,'expires_at':expiry??now+3600,'entitlement_version':version,'key_id':'m44c-test-only'}));
      final sig=await ed.sign(bytes,keyPair:signing);return '${CampusTrust.b64(bytes)}.${CampusTrust.b64(sig.bytes)}';
    }
    try{
      for(final platform in [TargetPlatform.android,TargetPlatform.iOS]){
        debugDefaultTargetPlatformOverride=platform;
        final account='fixture-${platform.name}';final good=await issue(account,device,2);
        expect(await CampusTrust.verify(good,account,requiredScope:'quota:ai_core'),isNotNull);
        expect(await CampusTrust.verify(good,'other',requiredScope:'quota:ai_core'),isNull);
        expect(await CampusTrust.verify(await issue(account,'foreign',2),account,requiredScope:'quota:ai_core'),isNull);
        expect(await CampusTrust.verify(await issue(account,device,1),account,requiredScope:'quota:ai_core'),isNull);
        expect(await CampusTrust.verify(await issue(account,device,2,expiry:now-1),account,requiredScope:'quota:ai_core'),isNull);
        expect(await CampusTrust.verify('${good.split('.').first}.${CampusTrust.b64(List<int>.filled(64,0))}',account,requiredScope:'quota:ai_core'),isNull);
        expect(await CampusTrust.verify(good,account,requiredScope:'quota:other'),isNull);
      }
    }finally{debugDefaultTargetPlatformOverride=null;}
  },skip:CampusTrust.keyId!='m44c-test-only');
  test('stale session or missing account cannot revalidate local publication',()async{
    AccountScope.clear();
    await expectLater(AcademicOfflinePackR99.requireSpent('ai_core','2026-12-14','op',1,AuthApi.sessionGeneration),throwsStateError);
    await expectLater(AcademicOfflinePackR99.requireSpent('ai_core','2026-12-14','op',1,AuthApi.sessionGeneration-1),throwsStateError);
  });
}
