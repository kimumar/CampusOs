import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:campusos_mobile/services/auth_api.dart';
import 'package:campusos_mobile/services/session_storage.dart';
import 'package:campusos_mobile/services/subscription055i.dart';
import 'package:campusos_mobile/services/account_scope.dart';

void main(){
  TestWidgetsFlutterBinding.ensureInitialized();
  const id='11111111-1111-4111-8111-111111111111';
  const vault=MethodChannel('campuswalk/device054');
  var meStatus=200,refreshStatus=200,rotations=0, logins=0;
  var malformed=false,paid=false;
  var profileId=id;
  Completer<void>? delay;
  Map<String,dynamic> profile(){
    final now=DateTime.now().toUtc();
    final end=now.add(const Duration(days:2)).toIso8601String();
    return {'id':profileId,'email':'fixture@example.invalid','email_verified':true,
      'academic_access':paid,'cwic_available':true,'pending_legal_acknowledgements':[],
      'subscription':{'state':paid?'paid':'no_trial','paid_access':paid,'academic_access':paid,
        'lifetime':false,'free_local_access':true,'maintenance_mode':false,'entitlement_version':1,
        'server_time':now.toIso8601String(),'paid_expires_at':paid?end:null,'expires_at':paid?end:null,
        'offline_hours':paid?48:24,'features':{'account':true,'academics':true,'gigs':paid,'opportunities':paid,'cv':true},
        'paid_features':['gigs','opportunities'],'remote_disabled_features':[]}};
  }
  http.Response reply(Object value,[int status=200])=>http.Response(jsonEncode(value),status,headers:{'content-type':'application/json'});
  Future<http.Response> handle(http.Request request) async {
    switch(request.url.path){
      case '/api/v1/auth/login/':logins++;return reply({'access':'fixture-access','refresh':'fixture-refresh','account_id':id});
      case '/api/v1/auth/refresh/':
        rotations++;
        if(delay!=null)await delay!.future;
        if(refreshStatus==0)throw http.ClientException('synthetic connection failure');
        if(refreshStatus!=200)return reply({'detail':'Synthetic renewal response'},refreshStatus);
        if(malformed)return reply({'unexpected':true});
        return reply({'access':'rotated-access','refresh':'rotated-refresh','account_id':id});
      case '/api/v1/auth/me/':
        if(meStatus==0)throw http.ClientException('synthetic connection failure');
        return meStatus==200?reply(profile()):reply({'detail':'Synthetic profile response'},meStatus);
      case '/api/v1/auth/logout/':return reply({'revoked':true});
      default:return reply({'results':[]});
    }
  }
  Future<T> mocked<T>(Future<T> Function() fn)=>http.runWithClient(fn,()=>MockClient(handle));
  setUp(()async{
    debugDefaultTargetPlatformOverride=TargetPlatform.android;
    FlutterSecureStorage.setMockInitialValues({});
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(vault,(call)async{
      switch(call.method){case 'vaultAvailable':return false;case 'vaultClear':return true;default:throw MissingPluginException();}
    });
    meStatus=200;refreshStatus=200;rotations=0;logins=0;profileId=id;malformed=false;paid=false;delay=null;
    await mocked(AuthApi.logout);
  });
  tearDown(()async{
    await mocked(AuthApi.logout);
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(vault,null);
    debugDefaultTargetPlatformOverride=null;
  });
  Future<void> login()=>mocked(()=>AuthApi.login('fixture@example.invalid','synthetic-password'));
  test('accepted sign-in survives transient profile failure without granting unverified offline access',()async{
    meStatus=503;
    await expectLater(login(),throwsA(isA<CampusAuthHttpException>()));
    expect(AuthApi.savedSignInNeedsRetry,isTrue);
    expect(await SessionStorage.readRefresh(),'fixture-refresh');
    expect(await SessionStorage.readVerifiedAccount(),isNull);
    expect(AuthApi.account,isNull);expect(AuthApi.freeLocalAccess,isFalse);
    expect(AuthApi.currentPremiumAccess,isFalse);
    meStatus=200;expect(await mocked(AuthApi.restore),isTrue);
    expect(AuthApi.account?['id'],id);expect(AuthApi.onlineSessionVerified,isTrue);
    expect(AuthApi.savedSignInNeedsRetry,isFalse);expect(logins,1);
  });
  test('an accepted session cannot publish another account profile',()async{
    profileId='22222222-2222-4222-8222-222222222222';
    await expectLater(login(),throwsA(isA<AuthSessionExpiredException>()));
    expect(AuthApi.account,isNull);expect(await SessionStorage.readRefresh(),isNull);
    expect(AuthApi.freeLocalAccess,isFalse);expect(AuthApi.savedSignInNeedsRetry,isFalse);
  });
  test('cold restore cannot publish a profile that disagrees with renewed identity',()async{
    await SessionStorage.writeRefresh('fixture-refresh');
    profileId='22222222-2222-4222-8222-222222222222';
    expect(await mocked(AuthApi.restore),isFalse);
    expect(AuthApi.account,isNull);expect(AuthApi.freeLocalAccess,isFalse);
    expect(await SessionStorage.readRefresh(),isNull);
  });
  test('logout clears pending sign-in and credential',()async{
    meStatus=503;await expectLater(login(),throwsA(isA<CampusAuthHttpException>()));
    await mocked(AuthApi.logout);expect(AuthApi.savedSignInNeedsRetry,isFalse);
    expect(await SessionStorage.readRefresh(),isNull);
    expect(AuthApi.account,isNull);
  });
  test('verified Free witness restores after one year without network',()async{
    await SessionStorage.writeRefresh('fixture-refresh');
    await SessionStorage.writeVerifiedAccount(profile(),refresh:'fixture-refresh',certificate:null,verifiedAt:DateTime.now().subtract(const Duration(days:365)));
    refreshStatus=0;
    expect(await mocked(AuthApi.restore),isTrue);
    expect(AuthApi.freeLocalAccess,isTrue);expect(AuthApi.onlineSessionVerified,isFalse);
    expect(AccountScope.id,id);expect(AuthApi.currentPremiumAccess,isFalse);
  });
  test('busy profile and transport failures do not end local session',()async{
    await login();final epoch=AuthApi.sessionGeneration;
    for(final status in [503,0]){
      meStatus=status;await expectLater(mocked(AuthApi.loadMe),throwsA(isA<CampusAuthHttpException>()));
      expect(AuthApi.sessionGeneration,epoch);expect(AuthApi.freeLocalAccess,isTrue);
      expect(AuthApi.onlineSessionVerified,isFalse);expect(AuthApi.account?['id'],id);
    }
    meStatus=200;await mocked(AuthApi.loadMe);expect(AuthApi.onlineSessionVerified,isTrue);
  });
  test('rotated token and failed profile keep secure Free witness',()async{
    paid=true;await login();expect(AuthApi.currentPremiumAccess,isTrue);
    await mocked(AuthApi.refresh);meStatus=503;
    await expectLater(mocked(AuthApi.loadMe),throwsA(isA<CampusAuthHttpException>()));
    expect(await SessionStorage.readRefresh(),'rotated-refresh');
    final record=await SessionStorage.readVerifiedAccount();expect(record,isNotNull);
    expect(record?['certificate_digest'],isNull);expect(AuthApi.currentPremiumAccess,isFalse);
    expect(AuthApi.freeLocalAccess,isTrue);
    meStatus=200;await mocked(AuthApi.loadMe);expect(AuthApi.currentPremiumAccess,isTrue);
  });
  test('refresh is single flight; malformed response is recoverable',()async{
    await login();delay=Completer<void>();
    await mocked(()async{final a=AuthApi.refresh(),b=AuthApi.refresh();delay!.complete();await Future.wait([a,b]);});
    expect(rotations,1);malformed=true;
    await expectLater(mocked(AuthApi.refresh),throwsA(isA<FormatException>()));
    expect(AuthApi.freeLocalAccess,isTrue);expect(AuthApi.onlineSessionVerified,isFalse);
    expect(await SessionStorage.readRefresh(),'rotated-refresh');
  });
  test('explicit refresh rejection terminates authorization',()async{
    await login();refreshStatus=401;
    await expectLater(mocked(AuthApi.refresh),throwsA(isA<AuthSessionExpiredException>()));
    expect(AuthApi.account,isNull);expect(AuthApi.freeLocalAccess,isFalse);
    expect(await SessionStorage.readVerifiedAccount(),isNull);
  });
  test('status and premium expiry policy are independent of Free duration',(){
    final now=DateTime.now().toUtc();final p=profile();
    final sub=p['subscription'] as Map;sub['paid_access']=true;sub['paid_expires_at']=now.toIso8601String();
    expect(Subscription055i.currentPremium(p,now),isFalse);
    expect(Subscription055i.freeOfflineCurrent(now.subtract(const Duration(days:365)),now),isTrue);
    for(final status in [0,408,409,429,500,503]) {
      expect(Subscription055i.recoverableVerification(status),isTrue);
    }
    expect(Subscription055i.recoverableVerification(401),isFalse);
    expect(Subscription055i.verificationAvailability(429),contains('rate limited'));
  });
}
