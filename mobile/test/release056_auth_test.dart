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
import 'package:campusos_mobile/services/trust052.dart';

const first = '11111111-1111-4111-8111-111111111111';
const second = '22222222-2222-4222-8222-222222222222';
const storage = FlutterSecureStorage();
const vault = MethodChannel('campuswalk/device054');
Map<String, dynamic> accountFixture(String id, String state, {bool verified = true}) {
  final paid = verified && (state == 'paid' || state == 'complimentary' || state == 'lifetime');
  final academic = verified && (paid || state == 'trial');
  final expires = DateTime.now().toUtc().add(const Duration(days: 3)).toIso8601String();
  return {'id': id, 'email': '$id@example.invalid', 'email_verified': verified,
    'academic_access': academic, 'paid_until': state == 'paid' ? expires : null,
    'complimentary_until': state == 'complimentary' ? expires : null,
    'complimentary_lifetime': state == 'lifetime', 'trial_ends_at': state == 'trial' ? expires : null,
    'cwic_available': true, 'offline_hours': 24,
    'subscription': {'state': state, 'paid_access': paid, 'free_local_access': verified, 'academic_access': academic, 'lifetime': state == 'lifetime',
      'expires_at': expires, 'paid_expires_at': paid && state != 'lifetime' ? expires : null, 'offline_hours': 24, 'features': {'academics': academic, 'gigs': paid,
        'opportunities': paid, 'cv': paid, 'circles': verified, 'connect': verified, 'connect_integration': academic,
        'worklife': verified, 'account': verified}}};
}
void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  String? nativeToken;
  bool available = true, cancel = false;
  String? nativeKind;
  int prompts = 0, meCalls = 0, rotations = 0, featureCalls = 0;
  int meStatus = 200, refreshStatus = 200;
  var info = accountFixture(first, 'paid');
  Completer<void>? delayMe;
  http.Response reply(Object data, [int status = 200]) => http.Response(jsonEncode(data), status, headers: {'content-type': 'application/json'});
  Future<http.Response> handle(http.Request request) async {
    switch (request.url.path) {
      case '/api/v1/auth/login/': return reply({'access':'access-fixture','refresh':'refresh-fixture'});
      case '/api/v1/auth/refresh/':
        rotations++;
        return refreshStatus == 200 ? reply({'access':'rotated-access','refresh':'rotated-refresh'}) : reply({}, refreshStatus);
      case '/api/v1/auth/logout/': return reply({'revoked':true});
      case '/api/v1/auth/me/':
        meCalls++;
        if (delayMe != null) await delayMe!.future;
        if (meStatus == 0) throw http.ClientException('isolated transport failure');
        return meStatus == 200 ? reply(info) : reply({}, meStatus);
      default:
        featureCalls++;
        return reply({'results':[],'allowed':true});
    }
  }
  Future<T> mocked<T>(Future<T> Function() fn) => http.runWithClient(fn, () => MockClient(handle));
  setUp(() async {
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
    FlutterSecureStorage.setMockInitialValues({});
    nativeToken = null; nativeKind = null; available = true; cancel = false; prompts = 0; meCalls = 0; rotations = 0;
    featureCalls = 0; meStatus = 200; refreshStatus = 200; delayMe = null;
    info = accountFixture(first, 'paid');
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(vault, (call) async {
      switch (call.method) {
        case 'vaultAvailable': return available;
        case 'vaultBiometricKind': return nativeKind;
        case 'vaultWrite': nativeToken = call.arguments as String; return true;
        case 'vaultRead': prompts++; if (cancel) throw PlatformException(code:'BIOMETRIC'); return nativeToken;
        case 'vaultClear': nativeToken = null; return true;
        default: throw MissingPluginException();
      }
    });
    await mocked(AuthApi.logout);
  });
  tearDown(() async {
    await mocked(AuthApi.logout);
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(vault, null);
    debugDefaultTargetPlatformOverride = null;
  });
  test('registration delivery failure preserves recovery code in exception', () async {
    await http.runWithClient(() async {
      await expectLater(AuthApi.register('student@example.invalid','Synthetic#12345'),
        throwsA(isA<CampusAuthHttpException>().having((e)=>e.code,'code','verification_delivery_failed')));
    },()=>MockClient((request) async=>reply({'detail':'Retry verification','code':'verification_delivery_failed'},503)));
  });
  test('pending verification sign-in returns a distinct error without session', () async {
    await http.runWithClient(() async {
      await expectLater(AuthApi.login('student@example.invalid','Synthetic#12345'),
        throwsA(isA<CampusAuthHttpException>().having((e)=>e.code,'code','email_verification_required')));
      expect(AuthApi.account,isNull);
    },()=>MockClient((request) async=>reply({'detail':'Verify your email','code':'email_verification_required'},403)));
  });
  test('logout revokes the latest rotated compatibility refresh token', () async {
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    await mocked(AuthApi.refresh);
    String? submitted;
    await http.runWithClient(AuthApi.logout, () => MockClient((request) async {
      if (request.url.path == '/api/v1/auth/logout/') {
        submitted = (jsonDecode(request.body) as Map)['refresh'] as String?;
        return reply({'revoked':true});
      }
      return reply({'results':[],'allowed':true});
    }));
    expect(submitted,'rotated-refresh');
    expect(AuthApi.account,isNull);
    expect(await SessionStorage.readRefresh(),isNull);
  });
  test('withdrawal request omits only a null policy revision', () async {
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    final bodies = <Map<String, dynamic>>[];
    await http.runWithClient(() async {
      await AuthApi.requestWithdrawalM01(100000, 'fixture-key', '001', '0123456789');
      await AuthApi.requestWithdrawalM01(100000, 'fixture-key', '001', '0123456789', policyRevision: 'revision-1');
      await AuthApi.requestWithdrawalM01(100000, 'fixture-key', '001', '0123456789', policyRevision: '');
    }, () => MockClient((request) async {
      expect(request.method, 'POST');
      expect(request.url.path, '/api/v1/auth/commerce/withdrawals/');
      bodies.add(Map<String, dynamic>.from(jsonDecode(request.body) as Map));
      return reply({'ok': true});
    }));
    const base = {'amount_kobo': 100000, 'request_key': 'fixture-key', 'bank_code': '001', 'account_number': '0123456789'};
    expect(bodies, [base, {...base, 'policy_revision': 'revision-1'}, {...base, 'policy_revision': ''}]);
  });
  test('iOS Face ID uses the same protected vault; type is not authorization', () async {
    debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
    nativeKind = 'face_id';
    expect((await CampusTrust.biometricKind()).name, 'faceId');
    expect(prompts, 0);
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    available = false;
    expect(await AuthApi.shouldOfferBiometric(), isFalse);
    available = true;
    expect(await AuthApi.shouldOfferBiometric(), isTrue);
    await mocked(() => AuthApi.setBiometric(true));
    expect(prompts, 1);
    expect(await storage.read(key:'campusos_refresh'), isNull);
    cancel = true;
    await expectLater(SessionStorage.readRefresh(), throwsA(isA<PlatformException>()));
  });
  test('compatibility build supports optional native vault without strict Trust flags', () async {
    expect(CampusTrust.configured, isFalse);
    expect(CampusTrust.localBiometrics, isTrue);
    expect(await CampusTrust.biometricAvailable(), isTrue);
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    expect(await AuthApi.shouldOfferBiometric(), isTrue);
    await mocked(() => AuthApi.setBiometric(true));
    expect(prompts, 1);
    expect(await CampusTrust.biometricOwner(), first);
    expect(await CampusTrust.biometricChoice(first), 'enabled');
    expect(await storage.read(key:'campusos_refresh'), isNull);
    expect(await SessionStorage.readRefresh(), 'refresh-fixture');
    expect(prompts, 2);
    cancel = true;
    await expectLater(SessionStorage.readRefresh(), throwsA(isA<PlatformException>()));
    expect(await storage.read(key:'campusos_refresh'), isNull);
  });
  test('cancelled enrollment preserves normal session; decline is account scoped', () async {
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    cancel = true;
    await expectLater(mocked(() => AuthApi.setBiometric(true)), throwsA(isA<PlatformException>()));
    expect(await CampusTrust.biometricEnabled(), isFalse);
    expect(await SessionStorage.readRefresh(), 'refresh-fixture');
    expect(await AuthApi.shouldOfferBiometric(), isTrue);
    expect(await CampusTrust.biometricChoice(first), isNull);
    await AuthApi.deferBiometric();
    expect(await AuthApi.shouldOfferBiometric(), isFalse);
    await mocked(AuthApi.logout);
    info = accountFixture(second, 'paid');
    await mocked(() => AuthApi.login('other@example.invalid', 'fixture-password'));
    expect(await AuthApi.shouldOfferBiometric(), isTrue);
    expect(await CampusTrust.biometricChoice(first), 'declined');
    expect(await CampusTrust.biometricChoice(second), isNull);
  });
  test('cancelled saved-session unlock can retry without weakening vault protection', () async {
    nativeToken = 'refresh-fixture';
    await CampusTrust.bindProtectedSession(first);
    cancel = true;
    expect(await mocked(AuthApi.restore), isFalse);
    expect(AuthApi.biometricRestoreNeedsSignIn, isTrue);
    expect(AuthApi.account, isNull);
    expect(await storage.read(key:'campusos_refresh'), isNull);
    cancel = false;
    expect(await mocked(AuthApi.restore), isTrue);
    expect(AuthApi.biometricRestoreNeedsSignIn, isFalse);
    expect(AuthApi.account?['id'], first);
    expect(await storage.read(key:'campusos_refresh'), isNull);
  });
  test('revoked saved credential does not offer a stale biometric retry', () async {
    nativeToken = 'refresh-fixture';
    await CampusTrust.bindProtectedSession(first);
    refreshStatus = 401;
    expect(await mocked(AuthApi.restore), isFalse);
    expect(AuthApi.biometricRestoreNeedsSignIn, isFalse);
    expect(AuthApi.account, isNull);
    expect(await SessionStorage.readRefresh(), isNull);
  });
  test('prior protected choice is reused without a password-login biometric prompt', () async {
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    await mocked(() => AuthApi.setBiometric(true));
    await mocked(AuthApi.logout);
    final before = prompts;
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    expect(prompts, before);
    expect(await CampusTrust.biometricEnabled(), isTrue);
    expect(await AuthApi.shouldOfferBiometric(), isFalse);
    expect(await storage.read(key:'campusos_refresh'), isNull);
    await mocked(AuthApi.logout);
    info = accountFixture(second, 'paid');
    await mocked(() => AuthApi.login('other@example.invalid', 'fixture-password'));
    expect(await CampusTrust.biometricEnabled(), isFalse);
    expect(nativeToken, isNull);
    expect(await CampusTrust.biometricChoice(first), 'enabled');
  });
  test('unavailable enrolled biometric cannot silently downgrade prior opt-in', () async {
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    await mocked(() => AuthApi.setBiometric(true));
    await mocked(AuthApi.logout); available = false;
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    expect(AuthApi.onlineSessionVerified, isTrue);
    expect(AuthApi.biometricRecoveryNeeded, isTrue);
    expect(await SessionStorage.readRefresh(), isNull);
    await mocked(() => AuthApi.refresh());
    expect(rotations, 1);
    expect(await SessionStorage.readRefresh(), isNull);
    expect(await CampusTrust.biometricChoice(first), 'enabled');
  });
  test('transport failure preserves only verified offline rights and bounded retry deduplicates', () async {
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    final expiry = AuthApi.offlineAccessUntil;
    meStatus = 0;
    await expectLater(mocked(AuthApi.loadMe), throwsA(isA<CampusAuthHttpException>()));
    expect(AuthApi.onlineSessionVerified, isFalse);
    expect(AuthApi.offlineAcademicAccess, isTrue);
    expect(AuthApi.offlineAccessUntil!.isAfter(expiry!), isFalse);
    expect(AuthApi.canOpenPaidOnline, isFalse);
    meStatus = 200; delayMe = Completer<void>(); final before = meCalls;
    await mocked(() async {
      final a = AuthApi.ensureOnline(); final b = AuthApi.ensureOnline();
      await Future<void>.delayed(Duration.zero); delayMe!.complete();
      await Future.wait([a,b]);
    });
    expect(meCalls, before + 1);
    expect(AuthApi.canOpenPaidOnline, isTrue);
  });
  test('temporary server 503 preserves verified local identity', () async {
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    meStatus = 503;
    await expectLater(mocked(AuthApi.loadMe), throwsA(isA<CampusAuthHttpException>()));
    expect(AuthApi.freeLocalAccess, isTrue);
    expect(AuthApi.canOpenPaidOnline, isFalse);
    meStatus = 200;
    await mocked(AuthApi.ensureOnline);
    expect(AuthApi.canOpenPaidOnline, isTrue);
  });
  test('403 is not offline access; revoked refresh returns to sign-in', () async {
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    meStatus = 403;
    await expectLater(mocked(AuthApi.loadMe), throwsA(isA<CampusAuthHttpException>().having((e)=>e.status,'status',403)));
    expect(AuthApi.onlineSessionVerified, isFalse);
    expect(AuthApi.offlineAcademicAccess, isFalse);
    meStatus = 401; refreshStatus = 401;
    await expectLater(mocked(AuthApi.loadMe), throwsA(isA<AuthSessionExpiredException>()));
    expect(AuthApi.account, isNull);
    expect(await SessionStorage.readRefresh(), isNull);
  });
  for (final state in ['paid','complimentary','lifetime','trial','expired','no_trial']) {
    test('feature policy: $state', () async {
      info = accountFixture(first, state);
      await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
      final paid = ['paid','complimentary','lifetime'].contains(state);
      expect(AuthApi.canOpenPaidOnline, paid);
      expect(AuthApi.canOpenCvOnline, paid);
      expect(AuthApi.canOpenCwic('opportunities/'), paid);
      expect(AuthApi.canOpenCwic('connect/'), isTrue);
      expect(AuthApi.canOpenCwic('worklife/'), isTrue);
      expect(AuthApi.canOpenCwic('circles/'), isTrue);
      if (!paid) {
        final before = featureCalls;
        await expectLater(mocked(() => AuthApi.gigs('jobs/')), throwsA(isA<CampusAuthHttpException>()));
        await expectLater(mocked(() => AuthApi.cwic('opportunities/')), throwsA(isA<CampusAuthHttpException>()));
        expect(featureCalls, before);
      }
    });
  }
  test('missing paid status does not grant career access', () async {
    info = accountFixture(first, 'paid');
    (info['subscription'] as Map).remove('paid_access');
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    expect(AuthApi.canOpenPaidOnline, isFalse);
    expect(AuthApi.canOpenCwic('opportunities/'), isFalse);
  });
  test('free study circle weekly quota message is preserved', () {
    final error = CampusAuthHttpException(429, 'Free access includes one scheduled or completed collaborative study session every seven days.');
    expect(AuthApi.verificationMessage(error), contains('one scheduled or completed collaborative study session every seven days'));
  });
  test('independent opportunity access does not unlock other CWIC routes', () async {
    info = accountFixture(first, 'paid');
    info['cwic_available'] = false;
    info['opportunities_available'] = true;
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    expect(AuthApi.canOpenCwic('opportunities/'), isTrue);
    expect(AuthApi.canOpenCwic('opportunities/applications/'), isTrue);
    expect(AuthApi.canOpenCwic('connect/'), isFalse);
    expect(AuthApi.canOpenCwic('circles/'), isFalse);
  });
  test('unverified email never opens feeds or enrollment', () async {
    info = accountFixture(first, 'paid', verified: false);
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    expect(await AuthApi.shouldOfferBiometric(), isFalse);
    expect(AuthApi.canOpenPaidOnline, isFalse);
    expect(AuthApi.canOpenCwic('connect/'), isFalse);
    expect(AuthApi.canOpenCwic('worklife/'), isFalse);
  });
  test('remote policy updates restrict indirect consumers without removing recovery', () async {
    await mocked(() => AuthApi.login('student@example.invalid', 'fixture-password'));
    final prior=AuthApi.remoteAccessFingerprint;
    expect(AuthApi.remoteFeatureEnabled('exam_rescue'), isTrue);
    expect(AuthApi.canOpenPaidOnline, isTrue);
    (info['subscription'] as Map)['remote_disabled_features']=['exam_rescue','gigs','connect'];
    info['remote_disabled_notifications']=['circle','insight'];
    await mocked(AuthApi.loadMe);
    expect(AuthApi.remoteAccessFingerprint, isNot(prior));
    expect(AuthApi.remoteFeatureEnabled('exam_rescue'), isFalse);
    expect(AuthApi.canOpenPaidOnline, isFalse);
    expect(AuthApi.canOpenCwic('connect/'), isFalse);
    expect(AuthApi.remoteNotificationEnabled('circle'), isFalse);
    expect(AuthApi.remoteNotificationEnabled('opportunity'), isTrue);
    expect(AuthApi.canOpenCwic('policies/'), isTrue);
    expect(AuthApi.remoteFeatureEnabled('account'), isTrue);
    final changed=AuthApi.remoteAccessFingerprint;
    await mocked(AuthApi.loadMe);
    expect(AuthApi.remoteAccessFingerprint, changed);
  });

}
