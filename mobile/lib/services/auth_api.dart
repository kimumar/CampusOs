import 'logical_route_m50a.dart';
import 'chat_delivery_m43b.dart';
import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;
import 'trust052.dart';
import 'push054.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'package:url_launcher/url_launcher.dart';
import 'session_storage.dart';
import 'account_scope.dart';
import 'api_endpoint_policy.dart';
import 'subscription055i.dart';
import 'feature_catalogue056.dart';
import 'study_reuse_m35b.dart';

// One request-owned cancellation handle. Closing its client never affects
// other app requests or the shared allowance ledger.
class AcademicRequestCancellation {
  bool _cancelled=false;
  http.Client? _client;
  void check(){if(_cancelled)throw StateError('Academic request cancelled.');}
  void attach(http.Client client){check();if(_client!=null)throw StateError('Request already attached.');_client=client;}
  void detach(http.Client client){if(identical(_client,client))_client=null;}
  void cancel(){_cancelled=true;_client?.close();_client=null;}
}

class CampusAuthHttpException implements Exception {
  const CampusAuthHttpException(this.status, this.message, {this.retryAfterSeconds,this.code});
  final String? code;
  final int status;
  final String message;
  final int? retryAfterSeconds;
  bool get temporary => status == 0 || status == 408 || status == 429 || status >= 500;
  @override String toString() => message;
}

class AuthSessionExpiredException implements Exception {
  const AuthSessionExpiredException();
  @override String toString() => 'Session expired. Please sign in again. Your local academic records remain on this device.';
}

class AuthApi {
  AuthApi._();
  static final math.Random _requestRandom=math.Random.secure();
  static String newIdempotencyKey(){
    final bytes=List<int>.generate(16,(_)=>_requestRandom.nextInt(256));
    bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
    final h=bytes.map((v)=>v.toRadixString(16).padLeft(2,'0')).join();
    return '${h.substring(0,8)}-${h.substring(8,12)}-${h.substring(12,16)}-${h.substring(16,20)}-${h.substring(20)}';
  }
  static const int buildNumber = int.fromEnvironment('CW_APP_BUILD', defaultValue: 1);
  static const String base = String.fromEnvironment('API_BASE_URL', defaultValue: 'http://127.0.0.1:8000');
  static Future<http.Response> _sendBounded(http.Request request, {Duration timeout = const Duration(seconds: 15), AcademicRequestCancellation? cancellation,void Function(int)? chatProgress,void Function()? chatGuard}) async {
    final client = http.Client();
    try {
      cancellation?.attach(client);
      final result=await client.send(request).then((response) async {
        if(chatProgress!=null&&response.statusCode==200&&response.headers['content-type']?.split(';').first.trim()==ChatDeliveryM43B.contentType){
          final value=await ChatDeliveryM43B.read(response.stream,(){cancellation?.check();chatGuard?.call();},chatProgress);
          return http.Response.bytes(utf8.encode(jsonEncode(value)),response.statusCode,headers:{...response.headers,'content-type':'application/json; charset=utf-8'},request:request);
        }
        return http.Response.fromStream(response);
      }).timeout(timeout);
      cancellation?.check();return result;
    } on TimeoutException {
      throw const CampusAuthHttpException(0,
          'Campus Walk could not reach its server. Check your connection and try again. If using a local test build, check the laptop IP and Wi-Fi.');
    } on http.ClientException {
      throw const CampusAuthHttpException(0,
          'Unable to connect to Campus Walk. Check your network and server address.');
    } finally {
      cancellation?.detach(client);client.close();
    }
  }
  static Future<Map<String,dynamic>>? _releaseInFlight;
  static Map<String,dynamic>? _releaseAdvisory;
  static int _releaseAdvisoryAt = -300000;
  static final Stopwatch _releaseClock = Stopwatch()..start();
  // Only the public banner may reuse a successful snapshot. Security polling
  // still requests fresh status and never authorizes from the advisory cache.
  static Future<Map<String,dynamic>> releaseStatus({bool advisory = false}) async {
    final pending = _releaseInFlight;
    if (pending != null) return Map<String,dynamic>.from(await pending);
    final cached = _releaseAdvisory;
    if (advisory && cached != null && _releaseClock.elapsedMilliseconds - _releaseAdvisoryAt < 300000) {
      return Map<String,dynamic>.from(cached);
    }
    final task = _fetchReleaseStatus();
    _releaseInFlight = task;
    try {
      final value = await task;
      _releaseAdvisory = Map<String,dynamic>.from(value);
      _releaseAdvisoryAt = _releaseClock.elapsedMilliseconds;
      return Map<String,dynamic>.from(value);
    } catch (_) {
      _releaseAdvisory = null;
      rethrow;
    } finally {
      if (identical(_releaseInFlight, task)) _releaseInFlight = null;
    }
  }
  static Future<Map<String,dynamic>> _fetchReleaseStatus() async {
    final origin = ApiEndpointPolicy.validate(base, releaseMode: !kDebugMode);
    final request = http.Request('GET', origin.replace(path: '/api/v1/release/'));
    request.followRedirects = false;
    request.headers['X-Campus-Build'] = buildNumber.toString();
    final response = await _sendBounded(request);
    if (response.statusCode != 200) {
      throw CampusAuthHttpException(response.statusCode, 'Release status is unavailable.');
    }
    return Map<String,dynamic>.from(jsonDecode(response.body) as Map);
  }
  // Monotonic per-operation cooldowns; never repeatedly hit a throttled endpoint.
  static final Stopwatch _requestClock = Stopwatch()..start();
  static final Map<String, int> _retryUntil = {};
  static String _retryMessage(int seconds) {
    final minutes = seconds ~/ 60;
    final remainder = seconds % 60;
    return 'Campus Walk needs a moment before retrying. Try again in ${minutes > 0 ? '${minutes}m ' : ''}${remainder}s.';
  }
  static int? _retrySeconds(http.Response response, Object? detail) {
    final header = int.tryParse(response.headers['retry-after'] ?? '');
    final raw = header ?? int.tryParse(RegExp(r'available in (\d+) second', caseSensitive: false).firstMatch(detail?.toString() ?? '')?.group(1) ?? '');
    return raw != null && raw > 0 ? raw : null;
  }
  static int _cooldownSeconds(String key) {
    final remaining = (_retryUntil[key] ?? 0) - _requestClock.elapsedMilliseconds;
    if (remaining <= 0) { _retryUntil.remove(key); return 0; }
    return (remaining + 999) ~/ 1000;
  }
  static int get signInCooldownSeconds {
    final paths = ['POST:login', 'POST:trust/login', 'POST:trust/challenge:login'];
    return paths.map(_cooldownSeconds).fold<int>(0, (a,b) => a > b ? a : b);
  }
  static void _checkCooldown(String key) {
    final seconds = _cooldownSeconds(key);
    if (seconds > 0) throw CampusAuthHttpException(429, _retryMessage(seconds), retryAfterSeconds: seconds);
  }
  static String? _access;
  // Expiry is a renewal hint only. Authorization still comes from the server.
  static bool get _accessRenewalDue {
    final parts = _access?.split('.');
    if (parts == null || parts.length != 3) return false;
    try {
      final claims = jsonDecode(utf8.decode(base64Url.decode(base64Url.normalize(parts[1]))));
      final exp = claims is Map ? claims['exp'] : null;
      return exp is int && exp <= _trustedNow().millisecondsSinceEpoch ~/ 1000 + 60;
    } catch (_) { return false; }
  }

  static String? _refresh;
  static Map<String, dynamic>? account;
  static final remotePolicyChanges = ValueNotifier<int>(0);
  static const _academicSwitches = {'courses','timetable','study','smart_notes','planner','recall','cgpa','academic_report','academic_coach','exam_rescue','questions','challenges','academic_search'};
  static bool remoteNotificationEnabled(String category) {
    final disabled=account?['remote_disabled_notifications'];
    return account != null && !(disabled is List && disabled.contains(category));
  }
  static bool remoteFeatureEnabled(String feature) {
    final policy=Subscription055i.snapshot(account);
    if(_signingOut || policy==null || !Subscription055i.permits(account,'account'))return false;
    if(_offlineMode && feature!='account' && !hasUsableAccess)return false;
    if(feature=='pulse')return false; // Retired aggregate, not personal progress.
    if(policy['maintenance_mode']==true && feature!='account')return false;
    final paid=policy['paid_features'];
    if((const {'gigs','opportunities'}.contains(feature) || (paid is List && paid.contains(feature))) && !currentPremiumAccess)return false;
    final disabled=policy['remote_disabled_features'];
    if(disabled is List && (disabled.contains(feature) || ((_academicSwitches.contains(feature) || feature=='connect_integration') && disabled.contains('academics'))))return false;
    if(feature=='connect_integration' && !Subscription055i.permits(account,'connect'))return false;
    if(feature!='account' && !_academicSwitches.contains(feature) && policy['features'] is Map && (policy['features'] as Map).containsKey(feature) && !Subscription055i.permits(account,feature))return false;
    final pending=account?['pending_legal_acknowledgements'];
    if(feature!='account' && pending is List && pending.whereType<Map>().any((r)=>const {'terms','privacy'}.contains(r['key']) || (feature=='gigs' && r['key']=='campus-gigs-disclaimer')))return false;
    return true;
  }
  static int _commercialTargetRevision=0;
  static int _privateConsentRevision=0;
  static void _privateConsentChanged(){_privateConsentRevision++;remotePolicyChanges.value++;}
  static String get remoteAccessFingerprint {
    final profile=account?['profile'];
    final audience=profile is Map ? [profile['institution_type'],profile['institution'],profile['department'],profile['level']] : [];
    final status=Subscription055i.snapshot(account);
    final pending=account?['pending_legal_acknowledgements'];
    final legal=pending is List ? (pending.whereType<Map>().map((r)=>'${r['key']}:${r['version']}').toList()..sort()) : <String>[];
    final disabled=status?['remote_disabled_features'];
    final switches=disabled is List ? (disabled.whereType<String>().toList()..sort()) : <String>[];
    final features=status?['features'];
    final entries=features is Map ? (features.keys.map((k)=>'$k:${features[k]}').toList()..sort()) : <String>[];
    return jsonEncode([_sessionEpoch,_commercialTargetRevision,_privateConsentRevision,audience,account?['id'],status?['entitlement_version'],status?['state'],status?['paid_access'],status?['paid_expires_at'],status?['expires_at'],status?['lifetime'],status?['advanced_generation_eligible'],status?['maintenance_mode'],status?['paid_features'],status?['free_local_access'],account?['email_verified'],account?['academic_access'],entries,switches,legal,account?['remote_disabled_notifications'],account?['ambassador_designated'],account?['cwic_available'],account?['opportunities_available'],onlineSessionVerified,currentPremiumAccess,hasUnlimitedAcademicUsage]);
  }
  static bool get legalReviewRequired {
    final pending=account?['pending_legal_acknowledgements'];
    return pending is List && pending.whereType<Map>().any((r)=>const {'terms','privacy'}.contains(r['key']));
  }
  static Future<Map<String,dynamic>> legalPolicies({Map<String,dynamic>? data}) async {
    await ensureOnline();
    return _call('policies',method:data==null?'GET':'POST',data:data);
  }

  static final sessionEnded = ValueNotifier<int>(0);
  static DateTime? _lastVerifiedOnlineUtc;
  static bool _offlineMode = false;
  static int? _verificationFailureStatus;
  static String get onlineAvailabilityMessage => Subscription055i.verificationAvailability(_verificationFailureStatus);
  static bool _recoverable(Object error) => error is! AuthSessionExpiredException &&
    (error is! CampusAuthHttpException || Subscription055i.recoverableVerification(error.status));
  static bool _confirmedRefreshRejection(CampusAuthHttpException error) =>
    (error.status==401 || error.status==403) && (!CampusTrust.enabled || error.code=='refresh_session_rejected');
  static bool _signingOut = false;
  // Fence local publication immediately, before slow notification/provider cleanup.
  static void beginSignOut() {
    if (_signingOut) return;
    _signingOut=true;
    _sessionEpoch++;
    remotePolicyChanges.value++;
  }
  static bool get onlineSessionVerified => !_signingOut && !_offlineMode && _access!=null && _lastVerifiedOnlineUtc!=null && _onlineElapsed.isRunning && _onlineElapsed.elapsed<const Duration(minutes:6);
  static final Stopwatch _onlineElapsed=Stopwatch();
  static bool get onlineCheckDue => !_onlineElapsed.isRunning || _onlineElapsed.elapsed>=const Duration(minutes:5);
  static DateTime? _signedExpiry;
  static DateTime? _signedPremiumExpiry;
  static DateTime? _signedAt;
  static final Stopwatch _signedElapsed=Stopwatch();
  static DateTime? _serverClockAnchor;
  static DateTime _trustedNow() {
    final now=DateTime.now().toUtc();
    final floor=_signedAt?.add(_signedElapsed.elapsed);
    final serverFloor = _onlineElapsed.isRunning ? _serverClockAnchor?.add(_onlineElapsed.elapsed) : null;
    final local = floor!=null && floor.isAfter(now)?floor:now;
    return serverFloor != null && serverFloor.isAfter(local) ? serverFloor : local;
  }
  // A local one-shot display boundary, not a new offline grant or network poll.
  static Duration? get nextDisplayBoundary {
    final now=_trustedNow();final status=Subscription055i.snapshot(account);
    final dates=<DateTime?>[_signedExpiry,_signedPremiumExpiry,offlineAccessUntil];
    for(final key in ['expires_at','paid_expires_at']){
      final raw=status?[key];if(raw is String && RegExp(r'(Z|[+-]\d{2}:\d{2})$').hasMatch(raw))dates.add(DateTime.tryParse(raw));
    }
    final future=dates.whereType<DateTime>().where((d)=>d.isAfter(now)).map((d)=>d.difference(now)).toList();
    if(onlineSessionVerified)future.add(const Duration(minutes:6)-_onlineElapsed.elapsed);
    if(future.isEmpty)return null;future.sort();return future.first;
  }
  static void _setSignedExpiry(DateTime? value,{DateTime? premium}) {
    final anchor=_trustedNow();
    _signedPremiumExpiry=value==null?null:premium;
    _signedExpiry=value;_signedAt=anchor;_signedElapsed..reset()..start();
  }
  static bool _androidPrepared=false;
  static Future<void> _prepareDevice() async {
    if(CampusTrust.usesAndroidAttestation && !_androidPrepared) {
      final enrollment=await _call('trust/android-key/challenge');
      await _call('trust/android-key/verify',data:await CampusTrust.prepareAndroidAttestation(enrollment['nonce'] as String));
      _androidPrepared=true;
    }
  }
  static Future<String> _nonce(String purpose) async {
    await _prepareDevice();
    return (await _call('trust/challenge',data:{'public_key':await CampusTrust.devicePublic(),'purpose':purpose}))['nonce'] as String;
  }
  static Future<Map<String,dynamic>> _proof(String purpose,{String binding=''}) async => CampusTrust.proof(purpose,await _nonce(purpose),binding:binding);
  static Future<void> _verifyAppIntegrity() async {
    if(!CampusTrust.enabled || !CampusTrust.integrityEnabled)return;
    final challenge=await _call('trust/integrity/challenge');
    if(challenge['valid']==true)return;
    await _call('trust/integrity/verify',data:await CampusTrust.attest(challenge));
  }
  static const _restoreChannel = MethodChannel('campuswalk/restore109');
  static bool get _androidRestore => CampusTrust.enabled && CampusTrust.requestProof && !kIsWeb && defaultTargetPlatform == TargetPlatform.android && Uri.tryParse(base)?.scheme == 'https';
  static Future<void> _clearAndroidRestore() async {
    if (!_androidRestore) return;
    try { await _restoreChannel.invokeMethod<bool>('blockRestore'); } catch (_) {}
    try { await _restoreChannel.invokeMethod<bool>('clear'); } catch (_) {}
  }
  static Future<void> _createAndroidRestore(int epoch) async {
    if (!_androidRestore || account == null || biometricRecoveryNeeded) return;
    // A failed optional system credential must not strand a successful login.
    try {
      if (await _restoreChannel.invokeMethod<bool>('needsRegistration') != true) return;
      final response = await _call('trust/restore/create-options');
      _requireEpoch(epoch);
      final options = response['options'] as Map;
      await _credentialWrite(() async {
        _requireEpoch(epoch);
        final raw = await _restoreChannel.invokeMethod<String>('create', jsonEncode(options));
        _requireEpoch(epoch);
        if (raw == null) return;
        final result = await _call('trust/restore/create-finish', data:{'credential':raw,'challenge':options['challenge']});
        _requireEpoch(epoch);
        if (result['registered']==true) await _restoreChannel.invokeMethod<bool>('registered');
      });
    } catch (_) { /* Ordinary password/social sign-in remains valid. */ }
  }
  static Future<bool> _tryAndroidRestore(int epoch) async {
    if (!_androidRestore) return false;
    try {
      if (await _restoreChannel.invokeMethod<bool>('mayRestore') != true) return false;
      _requireEpoch(epoch);
      await _prepareDevice();
      final response = await _call('trust/restore/get-options',data:{'public_key':await CampusTrust.devicePublic()});
      final options = response['options'] as Map;
      final raw = await _restoreChannel.invokeMethod<String>('get',jsonEncode(options));
      _requireEpoch(epoch);
      if (raw == null) return false;
      final proof = await CampusTrust.proof('restore_get',options['challenge'] as String,binding:await CampusTrust.digest(utf8.encode(raw)));
      final tokens = await _call('trust/restore/get-finish',data:{...proof,'credential':raw});
      _requireEpoch(epoch);
      await _acceptTokens(tokens);
      return account != null;
    } catch (_) { return false; }
  }
  // A server-accepted credential is not yet an authorized local account.
  // Keep a recoverable pending sign-in separate from profile/entitlement rights.
  static bool savedSignInNeedsRetry = false;
  static String? _pendingLoginAccount;
  static bool _pendingCredentialNeedsPersistence=false;
  static Future<void> _rememberAcceptedCredential(String id,int epoch) async {
    await _credentialWrite(() async {
      _requireEpoch(epoch);
      if(CampusTrust.enabled)await CampusTrust.rememberSessionKey();
      _requireEpoch(epoch);
      if (CampusTrust.localBiometrics && await CampusTrust.biometricChoice(id) == 'enabled') {
        try { await CampusTrust.savePreviouslyProtected(id, _refresh!); }
        catch (_) { await SessionStorage.clearRefresh(); biometricRecoveryNeeded = true; }
      } else {
        await SessionStorage.writeRefresh(_refresh);
      }
      _requireEpoch(epoch);
    });
  }
  static Future<void> _verifyAcceptedSignIn(int epoch,{bool verifyIntegrity=true}) async {
    _requireEpoch(epoch);
    if(verifyIntegrity) {
      try {await _verifyAppIntegrity();}
    on CampusAuthHttpException catch(error) {
      if(error.status==401 || error.status==403)throw const CampusAuthHttpException(409,'Device integrity needs online verification.',code:'integrity_verification_required');
      rethrow;
    }
    }
    _requireEpoch(epoch);
    await loadMe();
    _requireEpoch(epoch);
    if(CampusTrust.enabled)await CampusTrust.rememberAccountKey((account?['email']??'').toString());
    _requireEpoch(epoch);
  }
  static Future<void> _acceptTokens(Map<String,dynamic> tokens) async {
    final access=tokens['access'],refresh=tokens['refresh'];
    if(access is! String || access.isEmpty || refresh is! String || refresh.isEmpty)throw const FormatException('Invalid sign-in response');
    final suppliedId=tokens['account_id'];
    if(suppliedId!=null && (suppliedId is! String || !RegExp(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$').hasMatch(suppliedId)))throw const FormatException('Invalid account identity');
    // Never associate a previous account credential with newly verified data.
    if(_signingOut)throw const AuthSessionExpiredException();
    final signInEpoch=_sessionEpoch+1;
    await _invalidateAuthorization();
    _requireEpoch(signInEpoch);
    final epoch = _sessionEpoch;
    if(_signingOut)throw const AuthSessionExpiredException();
    _pendingLoginAccount=suppliedId as String?;_pendingCredentialNeedsPersistence=true;
    _access=access;_refresh=refresh;
    bool remembered=false;
    try {
      // The authenticated server's token response identifies the vault owner.
      // Persist only a credential (not access rights or an offline witness)
      // before the two subsequent network checks, so neither can force login.
      if(_pendingLoginAccount!=null){
        await _rememberAcceptedCredential(_pendingLoginAccount!,epoch);
        remembered=true;_pendingCredentialNeedsPersistence=false;
      }
      await _verifyAcceptedSignIn(epoch);
      // Compatibility responses lacking account_id defer persistence to /me.
      if(!remembered){await _rememberAcceptedCredential(account!['id'].toString(),epoch);_pendingCredentialNeedsPersistence=false;}
      _pendingLoginAccount=null;savedSignInNeedsRetry=false;
      await _createAndroidRestore(epoch);
    } catch(error) {
      if(epoch!=_sessionEpoch)rethrow;
      if(!_recoverable(error)){
        await _invalidateAuthorization();
        rethrow;
      }
      _pauseOnlinePublication(error is CampusAuthHttpException?error.status:null);
      // Only the existing, device-bound verified witness can enter Free offline.
      // A credential alone must leave the sign-in gate closed.
      bool offline=false;
      try {offline=await _restoreOfflineAccount(vaultVerified:true);} catch (_) {}
      _requireEpoch(epoch);
      if(offline){_pendingLoginAccount=null;savedSignInNeedsRetry=false;return;}
      account=null;AccountScope.clear();_lastVerifiedOnlineUtc=null;_setSignedExpiry(null);_offlineMode=false;
      savedSignInNeedsRetry=true;remotePolicyChanges.value++;
      rethrow;
    }
  }
  static bool biometricRecoveryNeeded = false;
  static bool biometricRestoreNeedsSignIn = false;
  // Serialize local credential transitions/rotation/cache writes, not network IO.
  static Future<void> _storageTail = Future<void>.value();
  static Future<T> _credentialWrite<T>(Future<T> Function() operation) {
    final result = _storageTail.then((_) => operation());
    _storageTail = result.then<void>((_) {}, onError: (Object error, StackTrace stackTrace) {});
    return result;
  }
  static void _requireEpoch(int epoch) {
    if (epoch != _sessionEpoch) throw const AuthSessionExpiredException();
  }
  // UI-only re-lock. Serialize native vault access with credential rotation.
  // A preference or device capability alone never authorizes an unlock.
  static Future<bool> requiresForegroundUnlock() async {
    if (!CampusTrust.localBiometrics) return false;
    final epoch = _sessionEpoch;
    final id = account?['id']?.toString();
    if (id == null) return true;
    return _credentialWrite(() async {
      _requireEpoch(epoch);
      final enabled = await CampusTrust.biometricEnabled();
      final choice = await CampusTrust.biometricChoice(id);
      _requireEpoch(epoch);
      return enabled || choice == 'enabled';
    });
  }
  static Future<bool> verifyForegroundUnlock() async {
    final epoch = _sessionEpoch;
    final id = account?['id']?.toString();
    if (!CampusTrust.localBiometrics || id == null) return false;
    return _credentialWrite(() async {
      _requireEpoch(epoch);
      if (biometricRecoveryNeeded || !await CampusTrust.biometricEnabled() ||
          await CampusTrust.biometricOwner() != id ||
          await CampusTrust.sessionStorageBlocked()) {
        return false;
      }
      final token = _refresh;
      if (token == null || token.isEmpty) return false;
      final verified = await CampusTrust.readVault();
      _requireEpoch(epoch);
      return account?['id']?.toString() == id && verified == token && _refresh == token;
    });
  }
  static Future<bool> shouldOfferBiometric() async {
    final id = account?['id']?.toString();
    final epoch = _sessionEpoch;
    if (!onlineSessionVerified || account?['email_verified'] != true || id == null) return false;
    final available = await CampusTrust.biometricAvailable();
    final choice = await CampusTrust.biometricChoice(id);
    return epoch == _sessionEpoch && account?['id']?.toString() == id &&
        onlineSessionVerified && available && choice == null;
  }
  static Future<void> deferBiometric() async {
    final id = account?['id']?.toString();
    if (id != null) await CampusTrust.declineBiometric(id);
  }
  static Future<void> setBiometric(bool enabled) async {
    final epoch = _sessionEpoch;
    await ensureOnline();
    await _credentialWrite(() async {
      _requireEpoch(epoch);
      final id = account?['id']?.toString();
      final token = _refresh;
      if (id == null || token == null || account?['email_verified'] != true) {
        throw StateError('Sign in with a verified account first.');
      }
      if (enabled) { await CampusTrust.enableBiometric(id, token); }
      else { await CampusTrust.disableBiometric(id, token); }
      _requireEpoch(epoch);
      biometricRecoveryNeeded = false;
    });
  }
  static String verificationMessage(Object error) {
    if (error is AuthSessionExpiredException) return 'Your session expired. Sign in again. Your academic records are safe.';
    if (error is CampusAuthHttpException) {
      if (error.status == 0) return 'Campus Walk cannot reach its server. Check your Wi-Fi or internet and retry.';
      if (error.status == 403) {
        if (account?['email_verified'] == false) return 'Verify your email before using online services.';
        if (error.message == 'Verified academic membership required') return 'Verify your academic membership before using Campus Connect or Study Circles.';
        if (error.message == 'Study Circles is currently unavailable for this account.' || error.message == 'Campus Connect access is unavailable') return error.message;
        if (error.message == 'Campus Gigs requires paid or complimentary access.') return error.message;
        return 'The server denied access. Check your account permissions or contact support.';
      }
      if (error.status == 429) {
        if (error.message.isNotEmpty && error.message != 'Too many requests.') return error.message;
        return 'Too many requests. Wait briefly, then retry.';
      }
      if (error.status >= 500) return 'Campus Walk is temporarily unavailable. Retry shortly.';
    }
    return 'Online verification is temporarily unavailable. Retry when possible.';
  }
  static Future<void> ensureOnline() async {
    final epoch = _sessionEpoch;
    if (_signingOut) throw const AuthSessionExpiredException();
    if (!onlineSessionVerified || onlineCheckDue || _accessRenewalDue) await loadMe();
    _requireEpoch(epoch);
    if (!onlineSessionVerified) throw CampusAuthHttpException(_verificationFailureStatus??409, onlineAvailabilityMessage);
    if (account?['email_verified'] != true) throw const CampusAuthHttpException(403, 'Verify your email before using online services.');
  }
  static Future<String> _providerToken(String provider,String nonce) async {
    if(!CampusTrust.browserProvider(provider))return CampusTrust.providerToken(provider,nonce);
    final secret=CampusTrust.browserSecret();
    final result=await _call('trust/browser/start',data:await CampusTrust.browserProof('start',provider,nonce,secret));
    final url=Uri.parse(result['url'] as String);
    final host=provider=='google'?'accounts.google.com':'appleid.apple.com';
    if(url.scheme!='https' || url.host!=host || url.userInfo.isNotEmpty || url.port!=443)throw StateError('Unexpected sign-in destination');
    if(!await launchUrl(url,mode:LaunchMode.externalApplication))throw StateError('Open your browser to sign in');
    final elapsed=Stopwatch()..start();
    // Browser remains external; user returns to Campus Walk after authorization.
    while(elapsed.elapsed < const Duration(minutes:5)) {
      await Future<void>.delayed(const Duration(seconds:5));
      final response=await _call('trust/browser/poll',data:await CampusTrust.browserProof('poll',provider,nonce,secret));
      if(response['status']=='ready' && response['identity_token'] is String)return response['identity_token'] as String;
    }
    throw StateError('Browser sign-in expired. Please try again.');
  }
  static Future<void> retireObsoleteKey(String email,String alias) async {
    if(_access!=null || _refresh!=null || account!=null)throw StateError('Sign out before removing an obsolete key');
    await CampusTrust.retireObsoleteAlias(email,alias,() async {
      final public=await CampusTrust.devicePublic();
      final nonce=(await _call('trust/challenge',data:{'public_key':public,'purpose':'retire'}))['nonce'] as String;
      final result=await _call('trust/device-retire',data:await CampusTrust.proof('retire',nonce));
      if(result['retired']!=true || result['key_id']!=await CampusTrust.deviceId())throw StateError('Server did not authorize key retirement');
    });
    _androidPrepared=false;
  }
  static Future<void> providerLogin(String provider,{bool register=false,String referralCode='',String localEmailHint='',Map<String,String> legalAcknowledgements=const {}}) async {
    final epoch=_sessionEpoch;
    await CampusTrust.cancelPendingReplacement();
    if(await CampusTrust.selectAccountKey(localEmailHint))_androidPrepared=false;
    final nonce=await _nonce('oauth');final token=await _providerToken(provider,nonce);
    _requireEpoch(epoch);
    final result=await _call('trust/oauth',data:{...await CampusTrust.proof('oauth',nonce,binding:await CampusTrust.digest(utf8.encode(token))),'provider':provider,'identity_token':token,'register':register,if(register)'legal_acknowledgements':legalAcknowledgements,if(register&&referralCode.trim().isNotEmpty)'referral_code':referralCode.trim().toUpperCase()});
    _requireEpoch(epoch);
    await _acceptTokens(result);
  }
  static Future<Map<String,dynamic>> _providerReauth(String provider) async {
    final nonce=await _nonce('reauth');final token=await _providerToken(provider,nonce);
    return {...await CampusTrust.proof('reauth',nonce,binding:await CampusTrust.digest(utf8.encode(token))),'provider':provider,'identity_token':token};
  }
  static Future<void> acknowledgeFinalistR153(String campaign,String caseId,String password,{String? reauthProvider}) async {
    final epoch=_sessionEpoch;
    final reauth=reauthProvider==null?null:await _providerReauth(reauthProvider);
    _requireEpoch(epoch);
    await sponsoredChallengesR70({'action':'finalist_ack','id':campaign,'case':caseId,'password':password,'reauth': ?reauth});
    _requireEpoch(epoch);
  }
  static Future<void> linkProvider(String provider,String password,{String? reauthProvider}) async {
    final reauth=reauthProvider==null?null:await _providerReauth(reauthProvider);
    final nonce=await _nonce('link');final token=await _providerToken(provider,nonce);
    await _call('trust/link',data:{...await CampusTrust.proof('link',nonce,binding:await CampusTrust.digest(utf8.encode(token))),'provider':provider,'identity_token':token,'password':password,'reauth': ?reauth});
  }
  static Future<void> prepareDeviceReplacement() async {
    await _invalidateAuthorization();
    await CampusTrust.beginKeyReplacement();
    _androidPrepared=false;
  }
  static Future<void> startDeviceRecovery(String email,String password) async {
    await _call('trust/recovery/start',data:{'email':email,'password':password,...await _proof('rec_start')});
  }
  static Future<void> finishDeviceRecovery(String email,String password,String code) async {
    final epoch=_sessionEpoch;
    final result=await _call('trust/recovery/finish',data:{'email':email,'password':password,'code':code,...await _proof('rec_finish',binding:await CampusTrust.digest(utf8.encode(code)))});
    _requireEpoch(epoch);
    await CampusTrust.completeKeyReplacement();
    _requireEpoch(epoch);
    await _acceptTokens(result);
  }
  static Future<void> recoverWithProvider(String provider,{String? code}) async {
    final epoch=_sessionEpoch;
    final purpose=code==null?'rec_start':'rec_finish';
    final nonce=await _nonce(purpose);
    final token=await _providerToken(provider,nonce);
    final digest=await CampusTrust.digest(utf8.encode(token));
    final binding=code==null?digest:'${await CampusTrust.digest(utf8.encode(code))}$digest';
    final result=await _call(code==null?'trust/recovery/start':'trust/recovery/finish',data:{'provider':provider,'identity_token':token,'code': ?code,...await CampusTrust.proof(purpose,nonce,binding:binding)});
    if(code!=null){_requireEpoch(epoch);await CampusTrust.completeKeyReplacement();_requireEpoch(epoch);await _acceptTokens(result);}
  }
  static Future<Map<String,dynamic>> linkedProviders()=>_call('trust/identities',method:'GET');
  static Future<void> unlinkProvider(String provider,String password,{String? reauthProvider}) async {
    final reauth=reauthProvider==null?null:await _providerReauth(reauthProvider);
    await _call('trust/identities',data:{'provider':provider,'password':password,'reauth': ?reauth,...await _proof('unlink',binding:provider)});
  }
  static Future<Map<String,dynamic>> trialAppealStatus()=>_call('trust/trial-appeal',method:'GET');
  static Future<void> submitTrialAppeal(String detail) async {await _call('trust/trial-appeal',data:{'detail':detail});}
  static Future<Map<String,dynamic>> registeredDevices()=>_call('trust/devices',method:'GET');
  static Future<void> revokeDevice(String id,String password,{String? reauthProvider}) async {
    final reauth=reauthProvider==null?null:await _providerReauth(reauthProvider);
    final epoch=_sessionEpoch;
    final current=await CampusTrust.deviceId();
    _requireEpoch(epoch);
    await _call('trust/devices',data:{'key_id':id,'password':password,'reauth': ?reauth});
    if(epoch==_sessionEpoch && id==current) await _invalidateAuthorization();
  }

  static DateTime? get offlineAccessUntil {
    if(CampusTrust.enabled) return _signedExpiry?.toLocal();
    final verified = _lastVerifiedOnlineUtc;
    if (verified == null) return null;
    final status = Subscription055i.snapshot(account);
    if (status == null || status['academic_access'] != true) return null;
    final rawHours = status['offline_hours'];
    if (rawHours is! int || rawHours <= 0) return null;
    final safeHours = rawHours > 24 ? 24 : rawHours;
    final offlineLimit = verified.add(Duration(hours: safeHours));
    if (status['lifetime'] == true) return offlineLimit.toLocal();
    final raw = status['expires_at'];
    if (raw is! String || !RegExp(r'(Z|[+-]\d{2}:\d{2})$').hasMatch(raw)) return null;
    final currentExpiry = DateTime.tryParse(raw);
    if (currentExpiry == null) return null;
    return currentExpiry.isBefore(offlineLimit) ? currentExpiry.toLocal() : offlineLimit.toLocal();
  }
  static bool get _onlineEntitled {
    final status = Subscription055i.snapshot(account);
    if (status != null) {
      if (status['academic_access'] != true) return false;
      if (status['lifetime'] == true) return true;
      final raw=status['expires_at'];
      return raw is String && RegExp(r'(Z|[+-]\d{2}:\d{2})$').hasMatch(raw) && DateTime.tryParse(raw)?.isAfter(_trustedNow()) == true;
    }
    return false; // No canonical subscription snapshot: no paid/trial authorization.
  }
  static bool get academicAccess => account?['academic_access'] == true && Subscription055i.permits(account, 'academics') &&
      onlineSessionVerified && _onlineEntitled;
  static bool get offlineAcademicAccess => !_signingOut && _offlineMode && !legalReviewRequired && account?['academic_access'] == true && Subscription055i.permits(account, 'academics') &&
      offlineAccessUntil?.isAfter(_trustedNow()) == true;
  // Free local records are not a subscription entitlement. A previously verified,
  // secure account/device cache has no Free time cutoff; online rights never
  // follow from this cache. Explicit account rejection still clears authorization.
  static bool get freeLocalAccess {
    final status = Subscription055i.snapshot(account);
    if (_signingOut || account?['email_verified'] != true || status?['free_local_access'] != true ||
        status?['features'] is! Map || !Subscription055i.permits(account, 'account')) {
      return false;
    }
    if (onlineSessionVerified) return true;
    final validated = _lastVerifiedOnlineUtc;
    if (kIsWeb || validated == null) return false;
    return !legalReviewRequired && status?['maintenance_mode']!=true && Subscription055i.freeOfflineCurrent(validated,_trustedNow());
  }
  // Scheduling horizon, not an access deadline. Do not schedule indefinitely.
  static DateTime? get freeReminderHorizon => freeLocalAccess ? _trustedNow().toLocal().add(const Duration(days:3)) : null;
  static bool get hasUsableAccess => freeLocalAccess || academicAccess || offlineAcademicAccess;
  static bool get hasAcademicIntelligence => (freeLocalAccess || academicAccess || offlineAcademicAccess) && remoteFeatureEnabled('study');
  // Paid-only feature authority is independent of academic feature switches.
  static bool get currentPremiumAccess => !_signingOut && Subscription055i.currentPremium(account,_trustedNow()) &&
      (onlineSessionVerified || (CampusTrust.enabled && _offlineMode && _signedPremiumExpiry?.isAfter(_trustedNow())==true));
  static bool get hasUnlimitedAcademicUsage => !_signingOut && Subscription055i.currentPremium(account,_trustedNow()) && ((onlineSessionVerified && _onlineEntitled) || (CampusTrust.enabled && offlineAcademicAccess && _signedPremiumExpiry?.isAfter(_trustedNow())==true));
  // Commercial eligibility is independent of academic availability or quota status.
  static bool get mayDisplayUnsolicitedAds => onlineSessionVerified &&
      account?['email_verified']==true && remoteFeatureEnabled('account') &&
      !protectedStudyBlocked && !currentPremiumAccess &&
      Subscription055i.confirmedFree(account) &&
      !legalReviewRequired;
  static bool get canOpenCommunityAmbassadorProgramme => onlineSessionVerified && account?['email_verified']==true && remoteFeatureEnabled('account');
  static bool get canOpenAmbassadorCentre => onlineSessionVerified && account?['email_verified']==true && account?['ambassador_designated']==true && remoteFeatureEnabled('account');
  static bool _protectedStudyBlocked=false;
  static int _protectedStudyRevision=0;
  static bool get protectedStudyBlocked=>_protectedStudyBlocked;
  static const protectedStudyFeatures={'academic_coach','study','smart_notes','questions','recall','exam_rescue','academic_search','academic_report'};
  static void _setProtectedStudy(bool blocked){
    if(blocked||_protectedStudyBlocked!=blocked)_protectedStudyRevision++;
    if(_protectedStudyBlocked!=blocked){_protectedStudyBlocked=blocked;remotePolicyChanges.value++;}
  }
  static Future<void> requireProtectedStudyAccess() async {
    final epoch=_sessionEpoch;
    if(onlineSessionVerified){
      final revision=_protectedStudyRevision;
      final result=await _call('academic/assessment-access',method:'GET');
      _requireEpoch(epoch);
      if(result['protected'] is! bool)throw StateError('Unable to verify study access.');
      if(result['protected']==true){_setProtectedStudy(true);}else if(revision==_protectedStudyRevision){_setProtectedStudy(false);}
    }
    _requireEpoch(epoch);
    if(_protectedStudyBlocked)throw StateError('Study assistance unavailable during protected competition. Reconnect after the window ends.');
  }
  static bool get onlineAcademicTools => onlineSessionVerified && freeLocalAccess && remoteFeatureEnabled('study');
  static void _pauseOnlinePublication(int? status) {
    _onlineElapsed.stop();_verificationFailureStatus=status;
    remotePolicyChanges.value++;
  }
  static Future<void> _clearPremiumOffline() async {
    _offlineAuthorityGeneration++;
    _setSignedExpiry(null);
    remotePolicyChanges.value++;
    // An absent certificate is sufficient to deny premium; the Free witness
    // remains bound to the same secure credential and verified device.
    final epoch=_sessionEpoch;
    try { await _credentialWrite(() async { _requireEpoch(epoch); await CampusTrust.saveCertificate(null); }); } catch (_) { /* In-memory premium is already denied; secure clock/version/witness checks still gate restoration. */ }
  }
  static Future<void> suspendUnverifiedAccess() async {
    _offlineAuthorityGeneration++;
    _onlineElapsed.stop();_lastVerifiedOnlineUtc=null;_offlineMode=false;_setSignedExpiry(null);
    remotePolicyChanges.value++;
    final epoch = _sessionEpoch;
    await _credentialWrite(() async {
      _requireEpoch(epoch);
      try {if(CampusTrust.enabled)await CampusTrust.saveCertificate(null);} finally {await SessionStorage.clearVerifiedAccount();}
    });
  }
  static bool get canOpenPaidOnline => _paidFeatureOnline('gigs');
  // Academic Plus is independent of whether the owner disables Gigs.
  // Server chat status and generation admission remain additional mandatory gates.
  static bool get canOpenAdvancedAiOnline => onlineAcademicTools &&
      remoteFeatureEnabled('academic_coach') && !protectedStudyBlocked &&
      Subscription055i.snapshot(account)?['advanced_generation_eligible']==true &&
      Subscription055i.currentPremium(account,_trustedNow());
  static bool get canOpenCvOnline => onlineSessionVerified && freeLocalAccess && remoteFeatureEnabled('cv');
  static bool _paidFeatureOnline(String feature) {
    return onlineSessionVerified && remoteFeatureEnabled(feature) && account?['email_verified']==true && Subscription055i.currentPremium(account,_trustedNow()) && Subscription055i.permits(account,feature);
  }
  static bool canOpenCwic(String path) {
    if(!onlineSessionVerified || account?['email_verified'] != true)return false;
    final uri=Uri.tryParse(path);
    if(uri==null || uri.hasScheme || uri.hasAuthority || uri.pathSegments.isEmpty)return false;
    final root = uri.pathSegments.first;
    if(_protectedStudyBlocked&&(root=='circles'||(root=='connect'&&uri.pathSegments.contains('import-preview'))))return false;
    final fullCwic = account?['cwic_available'] == true;
    final opportunityAvailable = account?['opportunities_available'] == true || fullCwic;
    if(root=='policies')return true;
    if (root == 'opportunities' ? !opportunityAvailable : !fullCwic) return false;
    if (FeatureCatalogue056.utilityRoots.contains(root)) return true;
    final feature = FeatureCatalogue056.routes[root];
    if (feature == null) return false;
    if (root == 'connect' && uri.pathSegments.contains('membership')) return Subscription055i.permits(account,'connect') || Subscription055i.permits(account,'circles');
    if (!remoteFeatureEnabled(feature)) return false;
    if (root == 'connect' && uri.pathSegments.contains('import-preview')) {
      if (!onlineAcademicTools || !remoteFeatureEnabled('connect_integration') || !Subscription055i.permits(account, 'connect_integration')) return false;
    }
    switch (FeatureCatalogue056.tiers[feature]) {
      case 'paid': return _paidFeatureOnline(feature);
      case 'academic': return onlineAcademicTools && Subscription055i.permits(account, feature);
      case 'free': return Subscription055i.permits(account, feature);
      default: return false;
    }
  }
  static Future<void> checkpointOfflineClock() async {
    if(!_offlineMode || _signedExpiry==null || !(offlineAcademicAccess || freeLocalAccess))return;
    // A suspicious clock invalidates time-limited privileges, not verified local ownership.
    try { if(!await CampusTrust.checkClockFloor(DateTime.now().toUtc()))await _clearPremiumOffline(); }
    catch (_) { await _clearPremiumOffline(); }
  }
  static Uri _uri(String path, {Map<String,String>? query}) {
    final origin = ApiEndpointPolicy.validate(base, releaseMode: !kDebugMode);
    return origin.replace(path: '/api/v1/auth/$path/', queryParameters: query);
  }
  static Map<String,String> get _headers => {'Content-Type':'application/json', 'X-Campus-Build':buildNumber.toString(), if (_access != null) 'Authorization':'Bearer $_access'};
  // Protect result publication from a locally observed policy change during a request.
  // Server entry/return authorization is still mandatory; this cannot grant access.
  static void _requirePublication(int epoch,String fingerprint,bool allowed) {
    _requireEpoch(epoch);
    if (_signingOut || !allowed || fingerprint!=remoteAccessFingerprint) {
      throw const CampusAuthHttpException(403,'Access changed. Refresh current state; do not automatically repeat the action.');
    }
  }
  static bool Function()? _protectedPublication(String path,String method,Map<String,dynamic>? data) {
    if(method=='GET'&&const {'commerce/dashboard','commerce/earnings','commerce/withdrawals','subscription'}.contains(path))return ()=>onlineSessionVerified && remoteFeatureEnabled('account');
    if(path=='academic/dashboard-layout')return ()=>onlineSessionVerified && hasUnlimitedAcademicUsage;
    if(path=='academic/assistant/image-input')return ()=>canOpenAdvancedAiOnline;
    if(path=='academic/assistant/chat'||path=='academic/assistant/generate'||path=='academic/brain-sync')return ()=>onlineAcademicTools && remoteFeatureEnabled('academic_coach') && !protectedStudyBlocked;
    if(path=='academic/exam-rescue/preview')return ()=>onlineAcademicTools && remoteFeatureEnabled('exam_rescue') && !protectedStudyBlocked;
    if(path=='academic/questions'||path=='academic/questions/score')return ()=>onlineAcademicTools && remoteFeatureEnabled('questions') && !protectedStudyBlocked;
    if(path=='academic/usage/status')return ()=>onlineAcademicTools;
    if(path=='growth/community-ambassadors')return ()=>canOpenCommunityAmbassadorProgramme;
    if(path=='growth/ambassadors' && method=='GET')return ()=>canOpenAmbassadorCentre;
    if(path=='campus/commercial-placement')return const {'browse','availability'}.contains(data?['action']) ? ()=>onlineSessionVerified && remoteFeatureEnabled('account') && !legalReviewRequired : ()=>mayDisplayUnsolicitedAds;
    if(path=='campus/student-deals'||path=='campus/university-league')return ()=>canOpenCwic('connect/');
    return null; // Auth, recovery, committed assessment and finance paths retain server-specific checks.
  }
  static Future<Map<String,dynamic>> _call(String path, {String method='POST', Map<String,dynamic>? data, Map<String,String>? query,String? idempotencyKey,void Function()? beforeSend,AcademicRequestCancellation? cancellation,void Function(int)? chatProgress}) async {
    cancellation?.check();final epoch = _sessionEpoch;
    if(_signingOut && !(const {'trust/logout-refresh','trust/logout','logout'}.contains(path)||(path=='trust/challenge'&&data?['purpose']=='logout')))throw const AuthSessionExpiredException();
    final publication = _protectedPublication(path,method,data);
    if (publication!=null) { await ensureOnline(); _requireEpoch(epoch); if(!publication())throw const CampusAuthHttpException(403,'Current feature access required.'); }
    final fingerprint=publication==null?null:remoteAccessFingerprint;
    final cooldownKey = path == 'trust/challenge' ? '$method:$path:${data?['purpose']}' : '$method:$path';
    _checkCooldown(cooldownKey);
    final request = http.Request(method, _uri(path,query:query));
    // A redirect must never forward an access or refresh token to a new host.
    request.followRedirects = false;
    request.headers.addAll(_headers);
    if(chatProgress!=null&&method=='POST'&&path=='academic/assistant/chat'&&const {'ask','generate'}.contains(data?['action']))request.headers[ChatDeliveryM43B.header]=ChatDeliveryM43B.version;
    if(method=='POST'&&(path=='academic/assistant/generate'||path=='academic/assistant/chat'||path=='academic/assistant/image-input'||path=='support-chat')){
      request.headers['Idempotency-Key']=idempotencyKey??newIdempotencyKey();
    }
    if (data != null) request.body = jsonEncode(data);
    final proofAccess = _access;
    if (proofAccess != null) request.headers.addAll(await CampusTrust.signedRequest(method, request.url, proofAccess, request.bodyBytes));
    _requireEpoch(epoch);
    if(publication!=null)_requirePublication(epoch,fingerprint!,publication());
    cancellation?.check();beforeSend?.call();
    final response = await _sendBounded(request, timeout: (path=='academic/assistant/generate'||path=='academic/assistant/chat'||path=='academic/assistant/image-input') && method=='POST' ? const Duration(seconds: 55) : const Duration(seconds: 15), cancellation:cancellation,chatProgress:chatProgress,chatGuard:(){_requireEpoch(epoch);if(publication!=null)_requirePublication(epoch,fingerprint!,publication());});
    cancellation?.check();_requireEpoch(epoch);
    if (response.isRedirect) {
      throw const FormatException('Unexpected API redirect. Check the Campus Walk server address.');
    }
    Map<String,dynamic> payload;
    try { payload = Map<String,dynamic>.from(jsonDecode(response.body) as Map); }
    catch (_) {
      if (response.statusCode == 429) {
        final seconds = _retrySeconds(response, null) ?? 5;
        _retryUntil[cooldownKey] = _requestClock.elapsedMilliseconds + seconds * 1000;
        throw CampusAuthHttpException(429, _retryMessage(seconds), retryAfterSeconds: seconds);
      }
      if (response.statusCode >= 400) throw CampusAuthHttpException(response.statusCode, 'Server request failed.');
      throw const FormatException('Server returned an unexpected response.');
    }
    if (response.statusCode >= 400) {
      if(publication!=null && response.statusCode==403){try{await loadMe();}catch(_){} _requireEpoch(epoch);}
      final message = payload['detail'] ?? payload['message'] ?? payload.values.join(', ');
      if(response.statusCode==409&&{'generation_request_replayed','core_request_replayed','ai_request_replayed'}.contains(payload['code'])){
        final code=payload['code'] is String?payload['code'] as String:'ai_request_replayed';
        throw CampusAuthHttpException(409,'This request was already reserved and will not be charged twice. A deliberate new submission will count as a new request.',code:code);
      }
      if (response.statusCode == 429 && payload['code'] == 'free_quota_exhausted') {
        throw CampusAuthHttpException(429, message.toString(),code:'free_quota_exhausted');
      }
      if (response.statusCode == 429) {
        final seconds = _retrySeconds(response, message) ?? 5;
        _retryUntil[cooldownKey] = _requestClock.elapsedMilliseconds + seconds * 1000;
        throw CampusAuthHttpException(429, _retryMessage(seconds), retryAfterSeconds: seconds);
      }
      throw CampusAuthHttpException(response.statusCode, message.toString(),code:payload['code'] is String ? payload['code'] as String : null);
    }
    if(publication!=null)_requirePublication(epoch,fingerprint!,publication());
    return payload;
  }
  static Future<List<Map<String,dynamic>>> registrationPolicies() async {
    final origin=ApiEndpointPolicy.validate(base,releaseMode:!kDebugMode);
    final request=http.Request('GET',origin.replace(path:'/api/v1/registration-policies/'));
    request.followRedirects=false;
    final response=await _sendBounded(request);
    if(response.statusCode!=200)throw CampusAuthHttpException(response.statusCode,'Registration policies unavailable.');
    final data=jsonDecode(response.body);
    if(data is! Map || data['documents'] is! List)throw const FormatException('Invalid registration policies.');
    return (data['documents'] as List).map((row)=>Map<String,dynamic>.from(row as Map)).toList();
  }
  static Future<String> register(String email, String password, {String referralCode = '', Map<String,String> legalAcknowledgements = const {}}) async =>
      (await _call('register', data:{'email':email,'password':password,'legal_acknowledgements':legalAcknowledgements,
        if (referralCode.trim().isNotEmpty) 'referral_code':referralCode.trim().toUpperCase()}))['message'].toString();
  static Future<String> verifyCode(String email, String code) async =>
      (await _call('verify-code', data:{'email':email,'code':code}))['message'].toString();
  static Future<String> verify(String uid, String token) async =>
      (await _call('verify-email', data:{'uid':uid,'token':token}))['message'].toString();
  static Future<String> resend(String email) async =>
      (await _call('resend-verification', data:{'email':email}))['message'].toString();
  static Future<String> resetRequest(String email) async =>
      (await _call('password-reset', data:{'email':email}))['message'].toString();
  static Future<String> resetConfirm(String uid,String token,String password) async =>
      (await _call('password-reset/confirm',data:{'uid':uid,'token':token,'password':password}))['message'].toString();
  static Future<void> login(String email,String password) async {
    final epoch=_sessionEpoch;
    await CampusTrust.cancelPendingReplacement();
    if(await CampusTrust.selectAccountKey(email))_androidPrepared=false;
    final tokens = CampusTrust.enabled
      ? await _call('trust/login',data:{'email':email,'password':password,...await _proof('login')})
      : await _call('login',data:{'email':email,'password':password});
    _requireEpoch(epoch);
    await _acceptTokens(tokens);
  }
  static Future<bool>? _restoring;
  // Only a saved-session prompt, never a second concurrent authentication flow.
  static Future<bool> restore() {
    if (_restoring != null) return _restoring!;
    if (account != null) return Future.value(false);
    _restoring = _restoreOnce().whenComplete(() { _restoring = null; });
    return _restoring!;
  }
  static Future<bool> _restoreOnce() async {
    final epoch = _sessionEpoch;
    biometricRestoreNeedsSignIn = false;
    bool protected = false;
    final pendingInMemory=savedSignInNeedsRetry && _refresh!=null;
    try {
      protected = CampusTrust.localBiometrics && await CampusTrust.biometricEnabled();
      _requireEpoch(epoch);
      final token = pendingInMemory && !protected ? _refresh : await SessionStorage.readRefresh();
      _requireEpoch(epoch);
      _refresh = token;
    } catch (_) {
      if (epoch == _sessionEpoch) {
        biometricRestoreNeedsSignIn = protected;
        savedSignInNeedsRetry = false;
        _refresh = null;
      }
      return false;
    }
    if (_refresh == null) { biometricRestoreNeedsSignIn = protected; return (protected || await CampusTrust.sessionStorageBlocked()) ? false : await _tryAndroidRestore(epoch); }
    bool restored = false, rotated=false;
    try {
      if(!pendingInMemory || _access==null || _accessRenewalDue){
        await CampusTrust.selectSavedSessionKey();
        _requireEpoch(epoch);
        _androidPrepared = false;
        await refresh();
        rotated=true;
      }
      _requireEpoch(epoch);
      await _verifyAcceptedSignIn(epoch,verifyIntegrity:!rotated);
      _requireEpoch(epoch);
      if(_pendingCredentialNeedsPersistence){
        await _rememberAcceptedCredential(account!['id'].toString(),epoch);
        _pendingCredentialNeedsPersistence=false;
      }
      restored = true;_pendingLoginAccount=null;savedSignInNeedsRetry=false;
      await _createAndroidRestore(epoch);
    } catch (error) {
      if (epoch == _sessionEpoch && _recoverable(error)) {
        _verificationFailureStatus=error is CampusAuthHttpException?error.status:null;
        try { restored = await _restoreOfflineAccount(vaultVerified:true); }
        catch (_) { /* Invalid or inaccessible cache cannot restore access. */ }
      }
    }
    if (epoch != _sessionEpoch) return false;
    if (!restored) {
      savedSignInNeedsRetry=_refresh!=null;
      _access = null; if(!savedSignInNeedsRetry)_refresh = null; account = null; remotePolicyChanges.value++; AccountScope.clear();
      _onlineElapsed.stop(); _lastVerifiedOnlineUtc = null; _offlineMode = false;
      biometricRestoreNeedsSignIn = protected;
    }
    if(restored){savedSignInNeedsRetry=false;_pendingLoginAccount=null;}
    return restored;
  }
  static Future<bool> _restoreOfflineAccount({bool vaultVerified=false}) async {
    final epoch = _sessionEpoch;
    final authority=_offlineAuthorityGeneration;
    if (_signingOut || _refresh == null || (!vaultVerified && account == null)) return false;
    final credential=_refresh!;
    final cached = await SessionStorage.readVerifiedAccount(refresh:credential);
    if (cached == null || cached['binding_version']!=1 || cached['refresh_digest']!=await CampusTrust.digest(utf8.encode(credential))) return false;
    final validatedAt = DateTime.tryParse((cached['verified_at'] ?? '').toString())?.toUtc();
    final info = cached['account'];
    final wall=_trustedNow();
    if (validatedAt == null || info is! Map) return false;
    final result = Map<String, dynamic>.from(info);
    final id=result['id']?.toString()??'';
    final status=Subscription055i.snapshot(result);
    if((_pendingLoginAccount!=null && _pendingLoginAccount!=id)||id.isEmpty||result['email_verified']!=true||!Subscription055i.permits(result,'account')||(result['academic_access']!=true&&status?['free_local_access']!=true))return false;
    if(account!=null && account?['id']?.toString()!=id)return false;
    if(CampusTrust.localBiometrics && await CampusTrust.biometricEnabled() && await CampusTrust.biometricOwner()!=id)return false;
    bool clockSafe=false;
    try {clockSafe=!wall.isBefore(validatedAt) && await CampusTrust.checkClockFloor(DateTime.now().toUtc());}
    catch (_) {/* Failed clock evidence never authorizes premium. */}
    DateTime? expiry,premium;
    if(CampusTrust.enabled) {
      final version=status?['entitlement_version'];
      if(version is! int||version<1)return false;
      if(!await CampusTrust.verifyFreeLocalIdentity(result['_free_local_device']?.toString()))return false;
      // Entitlement version advancement invalidates premium evidence, not a
      // verified local account. Explicit revocation still tombstones identity.
      try {
        final versionCurrent=await CampusTrust.recordEntitlementVersion(id,version,rejectOlder:true);
        final token=await CampusTrust.readCertificate();
        final digest=token==null?null:await CampusTrust.digest(utf8.encode(token));
        if(versionCurrent && clockSafe && cached['certificate_digest']==digest){
          expiry=await CampusTrust.verify(token,id,expectedVersion:version);
          premium=expiry!=null && status?['paid_access']==true ? await CampusTrust.verify(token,id,requiredScope:'premium',expectedVersion:version) : null;
        }
      }catch(_){expiry=null;premium=null; /* Missing premium evidence cannot deny verified Free ownership. */}
    }
    if(epoch!=_sessionEpoch||authority!=_offlineAuthorityGeneration||_signingOut||_refresh!=credential)return false;
    try { AccountScope.activate(id); } catch (_) { return false; }
    account=result;
    _lastVerifiedOnlineUtc=validatedAt;
    _offlineMode=true;
    _setSignedExpiry(expiry,premium:premium);
    _onlineElapsed.stop();_serverClockAnchor=null;
    remotePolicyChanges.value++;
    return true;
  }
  static Future<bool> tryOfflineAccess() => _restoreOfflineAccount();
  static Future<void>? _refreshing;
  static int? _refreshEpoch;
  static Future<void> refresh() {
    final epoch = _sessionEpoch;
    if (_refreshing != null && _refreshEpoch == epoch) return _refreshing!;
    _refreshEpoch = epoch;
    _refreshing = _refreshOnce().whenComplete(() {
      if (_refreshEpoch == epoch) { _refreshing = null; _refreshEpoch = null; }
    });
    return _refreshing!;
  }
  static Future<void> _refreshAfter(String? rejectedAccess) async {
    // A delayed 401 from an older request must not rotate the newer token again.
    if (_access != rejectedAccess && _access != null) return;
    await refresh();
  }
  static Future<void> _invalidateAuthorization() async {
    final hadAccount = account != null;
    _sessionEpoch++; _setProtectedStudy(false); biometricRecoveryNeeded = false; biometricRestoreNeedsSignIn = false; savedSignInNeedsRetry=false;_pendingLoginAccount=null;_pendingCredentialNeedsPersistence=false;
    _access=null;_refresh=null;account=null;remotePolicyChanges.value++;_lastVerifiedOnlineUtc=null;
    _offlineMode=false;_onlineElapsed.stop();_serverClockAnchor=null;_setSignedExpiry(null);AccountScope.clear();
    if (hadAccount) sessionEnded.value++;
    await _credentialWrite(() async {
      // Attempt every cleanup even if one native storage operation fails.
      try { await _clearAndroidRestore(); } finally {
      try { if (CampusTrust.localBiometrics) await CampusTrust.saveCertificate(null); } finally {
        try { await SessionStorage.clearVerifiedAccount(); } finally {
          try { await SessionStorage.clearRefresh(); } finally { await CampusTrust.clearSavedSessionKey(); }
        }
      }
      }
    });
  }
  static Future<void> _refreshOnce() async {
    if (_refresh == null) throw const AuthSessionExpiredException();
    final epoch = _sessionEpoch;
    late Map<String, dynamic> tokens;
    String? rotationId;
    bool rotationStarted=false;
    try {
      final raw=_refresh!;
      if(!kIsWeb && !biometricRecoveryNeeded){
        rotationId=await _credentialWrite(() async { _requireEpoch(epoch); return SessionStorage.rotationOperation(raw); });
        _requireEpoch(epoch);
      }
      if(CampusTrust.enabled){
        // Retry a rejected nonce/proof once with a fresh challenge only when
        // the server explicitly confirms rotation was not attempted.
        for(var attempt=0;;attempt++){
          Map<String,dynamic> proof;
          try {
            final digest=await CampusTrust.digest(utf8.encode(raw));
            final binding=rotationId==null?digest:await CampusTrust.digest(utf8.encode('CampusWalk/refresh-operation/v1:$digest:$rotationId'));
            proof=await _proof('refresh',binding:binding);
          }
          on CampusAuthHttpException catch(error){
            if(error.status==401||error.status==403)throw const CampusAuthHttpException(409,'Device proof requires verification.',code:'refresh_proof_rejected');
            rethrow;
          }
          _requireEpoch(epoch);
          if(rotationId!=null){
            await _credentialWrite(() async { _requireEpoch(epoch); await SessionStorage.beginRotation(raw,rotationId!); });
            rotationStarted=true;
            _requireEpoch(epoch);
          }
          try {tokens=await _call('trust/refresh',data:{'refresh':raw,'rotation_id':?rotationId,...proof});break;}
          on CampusAuthHttpException catch(error){
            if(error.code!='refresh_proof_rejected'||attempt>=1)rethrow;
          }
        }
      }else{
        // Compatibility bearer sessions retain strict server replay rejection.
        // The local journal still covers interrupted secure-store writes.
        if(rotationId!=null){
          await _credentialWrite(() async { _requireEpoch(epoch); await SessionStorage.beginRotation(raw,rotationId!); });
          rotationStarted=true;_requireEpoch(epoch);
        }
        tokens=await _call('refresh',data:{'refresh':raw});
      }
      await _credentialWrite(() async {
        _requireEpoch(epoch);
        // A successful reconnect/rotation invalidates the previous offline
        // projection, even if the subsequent /me request cannot finish.
        final nextAccess=tokens['access'];final nextRefresh=tokens['refresh'];
        if(nextAccess is! String || nextAccess.isEmpty || nextRefresh is! String || nextRefresh.isEmpty)throw const FormatException('Invalid renewal response');
        final expected=_pendingLoginAccount??account?['id']?.toString();
        final nextIdentity=tokens['account_id'];
        if(nextIdentity!=null && (nextIdentity is! String || !RegExp(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$').hasMatch(nextIdentity)))throw const FormatException('Invalid renewal identity');
        if(expected!=null && nextIdentity!=null && nextIdentity!=expected)throw const AuthSessionExpiredException();
        // On cold restore, the rotated credential is the server's first
        // identity evidence. Bind subsequent profile and witness checks to it.
        if(account==null && nextIdentity is String)_pendingLoginAccount=nextIdentity;
        Map<String,dynamic>? old;
        try {old=await SessionStorage.readVerifiedAccount(refresh:raw);} catch (_) {/* A damaged cache cannot prevent current credential persistence. */}
        final oldInfo=old?['account'];
        final oldTime=DateTime.tryParse('${old?['verified_at']??''}');
        final oldBound=old?['binding_version']==1 && old?['refresh_digest']==await CampusTrust.digest(utf8.encode(raw)) && oldInfo is Map && oldTime!=null;
        _requireEpoch(epoch);
        _offlineAuthorityGeneration++;
        _setSignedExpiry(null);_offlineMode=false;_onlineElapsed.stop();
        _requireEpoch(epoch);
        // Record the successor digest before changing the existing secure vault.
        // A crash on either side can restore the same Free identity, not premium.
        if(rotationId!=null)await SessionStorage.prepareRotation(raw,nextRefresh,rotationId);
        if (!biometricRecoveryNeeded) await SessionStorage.writeRefresh(nextRefresh);
        _access=nextAccess;_refresh=nextRefresh;
        if(CampusTrust.enabled) await CampusTrust.saveCertificate(null);
        var witnessCommitted=false;
        if (!biometricRecoveryNeeded) {
          final boundIdentity=_pendingLoginAccount??account?['id']?.toString();
          if(oldBound && (boundIdentity==null || boundIdentity==(oldInfo)['id']?.toString())) {
            // A successful rotation authenticates the same account/session but
            // does not confirm a current premium grant. Preserve only Free fallback.
            final cached=Map<String,dynamic>.from(oldInfo);
            await SessionStorage.writeVerifiedAccount(cached,refresh:nextRefresh,certificate:null,verifiedAt:oldTime);
            witnessCommitted=true;
          }
        }
        if(!witnessCommitted)await SessionStorage.clearVerifiedAccount();
        if(rotationId!=null)await SessionStorage.clearRotation();
        _requireEpoch(epoch);
      });
      _requireEpoch(epoch);
      if (CampusTrust.enabled) {
        try {await _verifyAppIntegrity();}
        on CampusAuthHttpException catch(error){
          if(error.status==401||error.status==403)throw const CampusAuthHttpException(409,'Device integrity needs online verification.',code:'integrity_verification_required');
          rethrow;
        }
      }
    } on CampusAuthHttpException catch (error) {
      if (_confirmedRefreshRejection(error)) {
        if (epoch == _sessionEpoch) await _invalidateAuthorization();
        throw const AuthSessionExpiredException();
      }
      if(epoch==_sessionEpoch){if(rotationStarted)_setSignedExpiry(null);_pauseOnlinePublication(error.status);}
      if(error.status==401||error.status==403||error.code=='refresh_proof_rejected'||error.code=='integrity_verification_required'){
        if(epoch==_sessionEpoch)await _clearPremiumOffline();
        throw const CampusAuthHttpException(409,'Device/session verification is required. Retry online.');
      }
      rethrow;
    } catch (error) {
      // Only explicit credential/session rejection ends an established session.
      // Malformed/temporary renewal responses fail online access, not local ownership.
      if(epoch==_sessionEpoch){
        if(error is AuthSessionExpiredException) {
          await _invalidateAuthorization();
        } else {if(rotationStarted)_setSignedExpiry(null);_pauseOnlinePublication(null);}
      }
      rethrow;
    }
  }
  static int _sessionEpoch = 0;
  static int _offlineAuthorityGeneration = 0;
  static int get sessionGeneration => _sessionEpoch;
  static Future<void>? _verifying;
  static int? _verificationEpoch;
  static Future<void> loadMe() {
    if (_signingOut) return Future<void>.error(const AuthSessionExpiredException());
    final epoch = _sessionEpoch;
    if (_verifying != null && _verificationEpoch == epoch) return _verifying!;
    _verificationEpoch = epoch;
    _verifying = _loadMeOnce().whenComplete(() {
      if (_verificationEpoch == epoch) { _verifying = null; _verificationEpoch = null; }
    });
    return _verifying!;
  }
  static Future<void> _loadMeOnce() async {
    final epoch = _sessionEpoch;
    try { await _loadMeVerified(epoch); }
    catch (error) {
      if (epoch == _sessionEpoch) {
        _onlineElapsed.stop();
        if (_recoverable(error)) {
          _verificationFailureStatus=error is CampusAuthHttpException?error.status:null;
          _offlineMode = false;
          if (account != null) {
            try { await _restoreOfflineAccount(); } catch (_) { /* No offline grant from failed storage. */ }
          }
          // Never erase a verified cache because a server is busy or unavailable.
          if(epoch==_sessionEpoch)remotePolicyChanges.value++;
        } else {
          try { await suspendUnverifiedAccess(); } catch (_) { /* In-memory rights are suspended. */ }
        }
      }
      rethrow;
    }
  }
  static Future<void> _loadMeVerified(int epoch) async {
    if (_access == null && _refresh == null) throw const AuthSessionExpiredException();
    if ((_access == null || _accessRenewalDue) && _refresh != null) await refresh();
    _requireEpoch(epoch);
    Map<String,dynamic> result;
    final attemptedAccess = _access;
    var profileAccess=_access,profileCredential=_refresh;
    try { result = await _call('me',method:'GET'); }
    on CampusAuthHttpException catch (error) {
      _requireEpoch(epoch);
      if (error.status != 401) rethrow;
      await _refreshAfter(attemptedAccess);
      _requireEpoch(epoch);
      final retryAccess = _access;
      profileAccess=_access;profileCredential=_refresh;
      try {result=await _call('me',method:'GET');}
      on CampusAuthHttpException catch(second){
        _requireEpoch(epoch);
        if(second.status==401){
          if (_access == retryAccess) {
            await _clearPremiumOffline();
            // A newly rotated credential can encounter a transient proof or
            // server response problem. Require fresh online verification.
            throw const CampusAuthHttpException(409,'Renewed session awaiting verification.');
          }
          throw const CampusAuthHttpException(409, 'Session renewed concurrently. Please retry.');
        }
        rethrow;
      }
    }
    _requireEpoch(epoch);
    final id = result['id']?.toString() ?? '';
    final projection=Subscription055i.snapshot(result);
    if(id.isEmpty || projection==null || projection['features'] is! Map || projection['free_local_access'] is! bool || result['email_verified'] is! bool)throw const FormatException('Incomplete account verification response');
    if ((_pendingLoginAccount!=null && _pendingLoginAccount!=id) || (account != null && account?['id']?.toString() != id)) {
      await _invalidateAuthorization(); throw const AuthSessionExpiredException();
    }
    void requireProfileSession(){
      _requireEpoch(epoch);
      if(_refresh!=profileCredential||_access!=profileAccess)throw const CampusAuthHttpException(409,'Session changed; reconnect to verify access.');
    }
    // A successful profile fetch is new authority evidence. Fence any old
    // offline record before requesting its matching signed envelope.
    await _credentialWrite(() async {
      requireProfileSession();
      if(CampusTrust.enabled){
        final version=projection['entitlement_version'];
        if(version is! int||version<1||!await CampusTrust.recordEntitlementVersion(id,version,rejectOlder:true)){
          _offlineAuthorityGeneration++;_setSignedExpiry(null);_onlineElapsed.stop();
          await CampusTrust.saveCertificate(null);
          throw const CampusAuthHttpException(409,'Entitlement version awaiting fresh verification.');
        }
      }
      _offlineAuthorityGeneration++;
      _setSignedExpiry(null);_offlineMode=false;_onlineElapsed.stop();
      _lastVerifiedOnlineUtc=null;
      final cachedResult=Map<String,dynamic>.from(result);
      if(CampusTrust.enabled){
        await CampusTrust.saveCertificate(null);
        cachedResult['_free_local_device']=await CampusTrust.deviceId();
      }
      requireProfileSession();
      // /me is authoritative for local identity. A subsequent certificate
      // outage must not erase the newly verified Free recovery path.
      if(!kIsWeb && _refresh!=null && result['email_verified']==true && Subscription055i.snapshot(result)?['free_local_access']==true && Subscription055i.permits(result,'account') && !biometricRecoveryNeeded){
        if(CampusTrust.localBiometrics && await CampusTrust.biometricEnabled()){
          final owner=await CampusTrust.biometricOwner();
          if(owner!=null && owner!=id)throw const AuthSessionExpiredException();
          if(owner==null)await CampusTrust.bindProtectedSession(id);
        }
        final wall=DateTime.now().toUtc();
        final serverTime=DateTime.tryParse('${Subscription055i.snapshot(result)?['server_time']??''}');
        final verifiedAt=serverTime!=null&&serverTime.isBefore(wall)?serverTime:wall;
        await SessionStorage.writeVerifiedAccount(cachedResult,refresh:_refresh!,certificate:null,verifiedAt:verifiedAt);
        requireProfileSession();
        AccountScope.activate(id);account=result;_lastVerifiedOnlineUtc=verifiedAt;
      } else if(!kIsWeb){
        await SessionStorage.clearVerifiedAccount();
      }
      _requireEpoch(epoch);
    });
    String? cert;
    if (CampusTrust.enabled) {
      try {
        final envelope=await _call('trust/entitlement',method:'GET');
        requireProfileSession();
        final version=envelope['entitlement_version'];
        if(version is! int || version<1 || version!=Subscription055i.snapshot(result)?['entitlement_version']) {
          // Do not publish a profile and certificate from different entitlement states.
          throw const CampusAuthHttpException(409,'Entitlement changed; reconnect to verify access.');
        }
        if(envelope['device_key_id']!=await CampusTrust.deviceId())throw const AuthSessionExpiredException();
        if(!Subscription055i.matchingOfflineProjection(result,envelope['offline_projection']))throw const CampusAuthHttpException(409,'Access policy changed; reconnect to verify access.');
        requireProfileSession();
        cert=envelope['offline_certificate'] as String?;
      }
      on CampusAuthHttpException catch(error) {
        _requireEpoch(epoch);
        if(error.code=='refresh_session_rejected'){
          await _invalidateAuthorization();throw const AuthSessionExpiredException();
        }
        if (error.status==401 || error.status==403) {
          await _clearPremiumOffline();
          throw const CampusAuthHttpException(409,'Signed access awaiting online verification.');
        }
        rethrow;
      }
    }
    try {
      await _credentialWrite(() async {
        requireProfileSession();
        if (CampusTrust.localBiometrics && await CampusTrust.biometricEnabled()) {
          final owner = await CampusTrust.biometricOwner();
          if (owner != null && owner != id) throw const AuthSessionExpiredException();
          // An unscoped historical vault is bound only after online server verification.
          if (owner == null) await CampusTrust.bindProtectedSession(id);
        }
        if (CampusTrust.enabled) {
          final version=Subscription055i.snapshot(result)?['entitlement_version'];
          if(version is! int || version<1 || !await CampusTrust.recordEntitlementVersion(id,version,rejectOlder:true)){
            _setSignedExpiry(null);await CampusTrust.saveCertificate(null);
            throw const CampusAuthHttpException(409,'Entitlement version awaiting fresh verification.');
          }
          final quotas=Subscription055i.snapshot(result)?['academic_quotas'];
          final revision=quotas is Map?quotas['revision']:null;
          if(revision is int&&revision>=0)await CampusTrust.recordQuotaPolicy(id,revision);
          final expiry=await CampusTrust.verify(cert,id,expectedVersion:version);
          final premium=expiry==null||Subscription055i.snapshot(result)?['paid_access']!=true?null:await CampusTrust.verify(cert,id,requiredScope:'premium',expectedVersion:version);
          if(expiry==null)cert=null;
          await CampusTrust.saveCertificate(cert);
          _requireEpoch(epoch);
          _setSignedExpiry(expiry,premium:premium);
        }
        _requireEpoch(epoch);
        AccountScope.activate(id);
        account = result;
        final wall=DateTime.now().toUtc();
        final serverTime=DateTime.tryParse((Subscription055i.snapshot(result)?['server_time'] ?? '').toString())?.toUtc();
        // Do not extend a locally verified window because the wall clock is ahead.
        final verifiedAt=serverTime!=null&&serverTime.isBefore(wall)?serverTime:wall;
        if (result['email_verified'] == true && (result['academic_access'] == true || Subscription055i.snapshot(result)?['free_local_access'] == true)) {
          try {
            final cachedResult = Map<String, dynamic>.from(result);
            if (CampusTrust.enabled) {
              cachedResult['_free_local_device'] = await CampusTrust.deviceId();
            }
            if(!kIsWeb && !await CampusTrust.checkClockFloor(wall)) { _setSignedExpiry(null); cert=null; if(CampusTrust.enabled)await CampusTrust.saveCertificate(null); }
            _requireEpoch(epoch);
            final credential=_refresh;
            if(credential!=null && !biometricRecoveryNeeded)await SessionStorage.writeVerifiedAccount(cachedResult,refresh:credential,certificate:cert,verifiedAt:verifiedAt);
          }
          catch (_) { /* Secure cache failure cannot invalidate a live login. */ }
        } else {
          _setSignedExpiry(null);
          if(CampusTrust.enabled)await CampusTrust.saveCertificate(null);
          await SessionStorage.clearVerifiedAccount();
        }
        _requireEpoch(epoch);
        _lastVerifiedOnlineUtc = verifiedAt;
        _serverClockAnchor = serverTime;
        _onlineElapsed..reset()..start();
        _offlineMode = false;
        _verificationFailureStatus=null;
        remotePolicyChanges.value++;
      });
    } on AuthSessionExpiredException {
      if (epoch == _sessionEpoch) await _invalidateAuthorization();
      rethrow;
    }
  }
  static DateTime get academicTrustedNow => _trustedNow();
  static int? get academicEntitlementVersion {
    final value=Subscription055i.snapshot(account)?['entitlement_version'];return value is int?value:null;
  }
  static int? _quotaRevisionSeen;
  static int? _quotaRevisionEpoch;
  static int? get academicQuotaRevision {
    final quotas=Subscription055i.snapshot(account)?['academic_quotas'];
    final revision=quotas is Map?quotas['revision']:null;
    final seen=_quotaRevisionEpoch==_sessionEpoch?_quotaRevisionSeen:null;
    if(revision is! int)return seen;
    return seen!=null&&seen>revision?seen:revision;
  }
  static void _observeQuotaRevision(Object? value) {
    if(value is! int||value<0)return;
    final current=academicQuotaRevision;
    _quotaRevisionSeen=current!=null&&current>value?current:value;_quotaRevisionEpoch=_sessionEpoch;
  }
  static Future<Map<String,dynamic>> dashboardLayoutR86({Map<String,dynamic>? layout,int? expectedRevision}) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!onlineSessionVerified || !hasUnlimitedAcademicUsage)throw StateError('Personalization unavailable.');
    final result=await _call('academic/dashboard-layout',method:layout==null?'GET':'PUT',data:layout==null?null:{'layout':layout,'expected_revision':expectedRevision});
    _requireEpoch(epoch);
    final owner=AccountScope.id,rev=result['revision'],raw=result['layout'];
    if(rev is! int||rev<0||raw is! Map||raw['missions_first'] is! bool||raw['pinned_tools'] is! List)throw StateError('Invalid dashboard revision');
    final signature=jsonEncode({'missions_first':raw['missions_first'],'pinned_tools':raw['pinned_tools']});
    final box=await Hive.openBox<dynamic>('campus_metadata_sync_r98');_requireEpoch(epoch);
    if(!AccountScope.active||AccountScope.id!=owner)throw StateError('Account changed');
    final key='$owner::dashboard_witness_r119',old=box.get(key);
    if(old is Map&&(rev<(old['revision'] as int)||(rev==old['revision']&&signature!=old['signature'])))throw StateError('Dashboard history requires assisted review');
    await box.put(key,{'revision':rev,'signature':signature});_requireEpoch(epoch);if(!onlineSessionVerified||!hasUnlimitedAcademicUsage)throw StateError('Personalization access changed.');return result;
  }
  static Future<Map<String,dynamic>> campusAiChatR161({Map<String,dynamic>? turn,String? idempotencyKey,void Function()? beforeSend,AcademicRequestCancellation? cancellation,StudyReuseM35B? reuse,String reuseScope='',void Function(int)? chatProgress}) async {
    cancellation?.check();
    if(turn!=null){for(final key in ['question','excerpt']){final v=turn[key];if(v!=null&&(v is! String||!LogicalRouteM50A.instructionSafe(v)))throw const FormatException('Unsafe academic instruction.');}}
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!onlineAcademicTools||!remoteFeatureEnabled('academic_coach'))throw StateError('Campus AI access unavailable.');
    await requireProtectedStudyAccess();_requireEpoch(epoch);
    final authority=remoteAccessFingerprint;
    void reuseGuard(){cancellation?.check();_requirePublication(epoch,authority,onlineAcademicTools&&remoteFeatureEnabled('academic_coach')&&!protectedStudyBlocked&&(turn?['action']!='generate'&&turn?['excerpt']==null||canOpenAdvancedAiOnline));beforeSend?.call();}
    final result=turn!=null&&reuse!=null?await reuse.send(jsonEncode([authority,reuseScope]),turn,(payload)=>_call('academic/assistant/chat',data:payload,idempotencyKey:idempotencyKey,beforeSend:reuseGuard,cancellation:cancellation,chatProgress:chatProgress),reuseGuard,discardOnError:(e)=>e is CampusAuthHttpException&&(e.code=='study_reuse_expired'||e.status==403)):await _call('academic/assistant/chat',method:turn==null?'GET':'POST',data:turn,idempotencyKey:idempotencyKey,beforeSend:reuseGuard,cancellation:cancellation,chatProgress:chatProgress);
    _requireEpoch(epoch);await requireProtectedStudyAccess();
    reuseGuard();_screenGeneratedM45C(result);return result;
  }
  static Future<Map<String,dynamic>> reviewedKnowledgeR301({required void Function() beforeSend,String? known,bool manifest=false,int? part,String? setDigest}) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);await requireProtectedStudyAccess();_requireEpoch(epoch);
    final authority=remoteAccessFingerprint;
    void guard(){_requirePublication(epoch,authority,onlineAcademicTools&&remoteFeatureEnabled('academic_coach')&&!protectedStudyBlocked);beforeSend();}
    guard();final result=await _call('academic/assistant/chat',method:'GET',query:{'status':'reviewed_knowledge','known':?known,if(manifest)'manifest':'1',if(part!=null)'part':part.toString(),'set_digest':?setDigest},beforeSend:guard);await requireProtectedStudyAccess();guard();return result;
  }
  /// One explicitly authorized, prepared image. No chat history, original file,
  /// filename, document index or retained reusable image request.
  static Future<Map<String,dynamic>> campusAiImageM39A({Uint8List? prepared,String? question,bool consent=false,String? idempotencyKey,void Function()? beforeSend,AcademicRequestCancellation? cancellation}) async {
    if(prepared!=null&&(!consent||prepared.isEmpty||prepared.length>256*1024||question==null||question.trim().isEmpty||question.length>300||beforeSend==null||idempotencyKey==null))throw StateError('Explicit image authorization required.');
    if(question!=null&&!LogicalRouteM50A.instructionSafe(question))throw const FormatException('Unsafe academic instruction.');
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);await requireProtectedStudyAccess();_requireEpoch(epoch);
    if(!canOpenAdvancedAiOnline)throw StateError('Current Plus academic access required.');
    final authority=remoteAccessFingerprint;
    void guard(){cancellation?.check();_requirePublication(epoch,authority,canOpenAdvancedAiOnline);beforeSend?.call();}
    guard();final result=await _call('academic/assistant/image-input',method:prepared==null?'GET':'POST',data:prepared==null?null:{'image':base64Encode(prepared),'question':question!.trim(),'mode':'explain_image','consent':true},idempotencyKey:idempotencyKey,beforeSend:guard,cancellation:cancellation);
    guard();await requireProtectedStudyAccess();guard();_screenGeneratedM45C(result);return result;
  }
  static Future<bool> cancelCampusAiInferenceR218(String requestId,int expectedSession) async {
    _requireEpoch(expectedSession);
    if(!onlineAcademicTools||!remoteFeatureEnabled('academic_coach'))return false;
    final result=await _call('academic/assistant/chat',data:{'action':'cancel_inference'},idempotencyKey:requestId);
    _requireEpoch(expectedSession);return result['status']=='cancellation_requested';
  }
  static Future<Map<String,dynamic>> academicGenerationR90({String? excerpt,String? question,String mode='explain',bool consent=false,String origin='assistant',String? idempotencyKey,StudyReuseM35B? reuse,void Function()? beforeSend,AcademicRequestCancellation? cancellation}) async {
    cancellation?.check();
    if((question!=null&&!LogicalRouteM50A.instructionSafe(question))||(excerpt!=null&&!LogicalRouteM50A.instructionSafe(excerpt)))throw const FormatException('Unsafe academic instruction.');
    const origins={'assistant','coach','smart_notes','study_material','mock','recall','exam_rescue','free_promo'};if(!origins.contains(origin))throw ArgumentError('Unknown academic feature');
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!onlineAcademicTools || !remoteFeatureEnabled('academic_coach'))throw StateError('Academic access unavailable.');
    if(excerpt!=null&&(origin=='free_promo'||!canOpenAdvancedAiOnline))throw StateError('Current Plus generation access required.');
    if(excerpt!=null&&!consent)throw StateError('Explicit consent required.');
    final authority=remoteAccessFingerprint;
    void reuseGuard(){cancellation?.check();_requirePublication(epoch,authority,onlineAcademicTools&&remoteFeatureEnabled('academic_coach')&&!protectedStudyBlocked&&(excerpt==null||(origin!='free_promo'&&canOpenAdvancedAiOnline)));beforeSend?.call();}
    final data=excerpt==null?null:<String,dynamic>{'excerpt':excerpt,'question':question,'mode':mode,'consent':consent};
    final result=data!=null&&reuse!=null?await reuse.send(jsonEncode([authority,origin]),data,(payload)=>_call('academic/assistant/generate',query:{'origin':origin},data:payload,idempotencyKey:idempotencyKey,beforeSend:reuseGuard,cancellation:cancellation),reuseGuard,discardOnError:(e)=>e is CampusAuthHttpException&&(e.code=='study_reuse_expired'||e.status==403)):await _call('academic/assistant/generate',query:{'origin':origin},method:excerpt==null?'GET':'POST',data:data,idempotencyKey:idempotencyKey,beforeSend:reuseGuard,cancellation:cancellation);
    await requireProtectedStudyAccess();reuseGuard();_screenGeneratedM45C(result);return result;
  }
  static void _screenGeneratedM45C(Map<String,dynamic> result){
    if(result['generated']!=true)return;
    if(['local_action','confirmation','tool','tool_call','tool_calls'].any(result.containsKey))throw const FormatException('Invalid generated action.');
    for(final key in ['answer','evidence','practice_question','notice']){final value=result[key];if(value!=null&&(value is! String||!LogicalRouteM50A.instructionSafe(value)))throw const FormatException('Unsafe generated academic content.');}
  }
  static Future<Map<String,dynamic>> academicUsageStatus() async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    final result=await _call('academic/usage/status',method:'GET');_requireEpoch(epoch);_observeQuotaRevision(result['revision']);return result;
  }
  static Future<Map<String,dynamic>> reconcilePersonalChallenges(Map<String,String> starts) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    final result=await _call('academic/usage/active',data:{'action':'reconcile_challenges','starts':starts});_requireEpoch(epoch);return result;
  }
  static Future<Set<String>> inspectSavedScenarios(List<String> identifiers) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    final active=<String>{};
    for(var start=0;start<identifiers.length;start+=1000){
      final end=start+1000<identifiers.length?start+1000:identifiers.length;
      final result=await _call('academic/usage/active',data:{'action':'inspect_saved','identifiers':identifiers.sublist(start,end)});_requireEpoch(epoch);
      final ids=result['active'];if(ids is! List)throw const FormatException('Saved slot status unavailable.');
      active.addAll(ids.whereType<String>());
    }
    return active;
  }
  static Future<Map<String,dynamic>> academicActiveSlot(String feature,String identifier,{bool release=false,bool reservationHandle=false}) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    final result=await _call('academic/usage/active',data:{'feature':feature,'identifier':identifier,'release':release,if(reservationHandle)'reservation_handle':true});_requireEpoch(epoch);return result;
  }
  static Future<Map<String,dynamic>> recordAcademicUsage(String feature,String operation,int amount,{String? expectedWindow,bool offlineReservation=false}) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!onlineSessionVerified || !freeLocalAccess) throw StateError('Connect to verify your advanced usage allowance. Your saved academic work remains available offline.');
    final result=await _call('academic/usage',data:{'feature':feature,'operation':operation,'amount':amount,'expected_window':?expectedWindow,if(offlineReservation)'offline_reservation':true});_requireEpoch(epoch);_observeQuotaRevision(result['policy_revision']);return result;
  }
  static Future<Map<String,dynamic>> reconcileAcademicOfflineR99(List<Map<String,dynamic>> reports)async{
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!onlineAcademicTools)throw StateError('Verified online access required.');
    final result=await _call('academic/usage',data:{'offline_reports':reports,'reconcile_version':2});_requireEpoch(epoch);return result;
  }
  static Future<Map<String,dynamic>> examRescueM02(List<Map<String,dynamic>> topics, int dailyMinutes, {bool catchUp=false, Map<String,int> availability=const {}}) {
    if (!onlineAcademicTools || !remoteFeatureEnabled('exam_rescue')) throw StateError('Connect to generate a rescue plan.');
    return _call('academic/exam-rescue/preview', data:{'topics':topics,'daily_available_minutes':dailyMinutes,if(availability.isNotEmpty)'available_minutes_by_date':availability,if(catchUp)'catch_up':true});
  }
  static Future<Map<String,dynamic>> institutionalQuestionsM02({int course=0,int after=0}) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!onlineAcademicTools || !remoteFeatureEnabled('questions'))throw StateError('Connect to your verified account to use the question bank.');
    return _call('academic/questions',method:'GET',query:{'course':'$course','after':'$after'});
  }
  static Future<Map<String,dynamic>> scoreInstitutionalM02(List<int> ids,Map<String,int> answers) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!onlineAcademicTools || !remoteFeatureEnabled('questions'))throw StateError('Connect to your verified account to use the question bank.');
    return _call('academic/questions/score',data:{'ids':ids,'answers':answers});
  }
  static Future<Map<String,dynamic>> serverGrowthM03(Map<String,dynamic>? action) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!hasUsableAccess||_offlineMode)throw StateError('Verified online access required.');
    final result=action==null?await _call('growth/goals',method:'GET'):await _call('growth/goals',data:action);
    _requireEpoch(epoch);return result;
  }
  static Future<Map<String,dynamic>> communityAmbassadorM48A([Map<String,dynamic>? action]) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!canOpenCommunityAmbassadorProgramme)throw StateError('Current student account required.');
    final result=action==null?await _call('growth/community-ambassadors',method:'GET'):await _call('growth/community-ambassadors',data:action);
    _requireEpoch(epoch);return result;
  }
  static Future<Map<String,dynamic>> ambassadorM16(Map<String,dynamic>? action, {String? beforeWeek}) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!canOpenAmbassadorCentre)throw StateError('Current ambassador appointment required.');
    final query=<String,String>{'centre':'1','before_week':?beforeWeek};
    final result=action==null?await _call('growth/ambassadors',method:'GET',query:query):await _call('growth/ambassadors',data:action,query:query);
    _requireEpoch(epoch);return result;
  }
  static Future<Map<String,dynamic>> playBillingStatusM01() => _call('commerce/play/status', method:'GET',query:{'promotion':'1'});
  static Future<Map<String,dynamic>> playReserveM01([Map<String,dynamic>? expected]) => _call('commerce/play/reserve', data:expected??{});
  static Future<Map<String,dynamic>> playVerifyM01(String token) => _call('commerce/play/verify', data:{'token':token});
  static Future<Map<String,dynamic>>? _policyRevisionInFlight;
  static int? _policyRevisionEpoch;
  static String? _policyRevisionAccount;
  // Concurrent reads may share one request only within the exact account and
  // session. No time-based caching or reuse by protected write endpoints.
  static Future<Map<String,dynamic>> accountPolicyRevisionM09() async {
    final epoch = _sessionEpoch;
    final id = account?['id']?.toString();
    if (id == null) throw StateError('Account required');
    final pending = _policyRevisionInFlight;
    if (pending != null && _policyRevisionEpoch == epoch && _policyRevisionAccount == id) {
      final value = await pending;
      _requireEpoch(epoch);
      if (account?['id']?.toString() != id) throw StateError('Account changed');
      return Map<String,dynamic>.from(value);
    }
    final task = _fetchAccountPolicyRevisionM09();
    _policyRevisionInFlight = task;
    _policyRevisionEpoch = epoch;
    _policyRevisionAccount = id;
    try {
      final value = await task;
      _requireEpoch(epoch);
      if (account?['id']?.toString() != id) throw StateError('Account changed');
      return Map<String,dynamic>.from(value);
    } finally {
      if (identical(_policyRevisionInFlight, task)) {
        _policyRevisionInFlight = null;
        _policyRevisionEpoch = null;
        _policyRevisionAccount = null;
      }
    }
  }
  static Future<Map<String,dynamic>> _fetchAccountPolicyRevisionM09() async {
    final epoch=_sessionEpoch;
    final id=account?['id']?.toString();
    final result=await _call('commerce/policy-revision',method:'GET');
    _requireEpoch(epoch);
    if(id!=null&&account?['id']?.toString()==id&&result['account_id']?.toString()==id&&result['ambassador_designated'] is bool){
      if(account?['ambassador_designated']!=result['ambassador_designated']){
        account={...account!,'ambassador_designated':result['ambassador_designated']};
        remotePolicyChanges.value++;
      }
    }
    return result;
  }
  static Future<Map<String,dynamic>> accountDashboardM16() => _call('commerce/dashboard', method:'GET');
  static Future<Map<String,dynamic>> studentEarningsM01() => _call('commerce/earnings', method:'GET');
  static Future<Map<String,dynamic>> studentWithdrawalsM01() => _call('commerce/withdrawals', method:'GET');
  static Future<Map<String,dynamic>> requestWithdrawalM01(int amount, String key, String bankCode, String accountNumber, {String? policyRevision}) => _call('commerce/withdrawals', data:{'amount_kobo':amount,'request_key':key,'bank_code':bankCode,'account_number':accountNumber,'policy_revision': ?policyRevision});
  static Future<Map<String,dynamic>> commercialPlacementR70(String placement,{String? token,String? visit,String? action,String? field}) => _call('campus/commercial-placement',data:{'placement':placement,'action':action??(token==null?'view':'click'),'field':?field,'token':?token,if(token==null && action!='browse')'visit':visit??newIdempotencyKey()});
  static Future<Uint8List> commercialMediaM27B(String token,String field) async {
    if(!RegExp(r'^[a-f0-9]{32}$').hasMatch(token)||!{'image','logo','video'}.contains(field))throw const FormatException('Invalid creative');
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    if(!mayDisplayUnsolicitedAds)throw const FormatException('Creative unavailable');
    final fingerprint=remoteAccessFingerprint;
    final request=http.Request('GET',_uri('campus/commercial-placement/$token/$field'))..followRedirects=false;
    request.headers.addAll(_headers);final access=_access;
    if(access!=null)request.headers.addAll(await CampusTrust.signedRequest('GET',request.url,access,request.bodyBytes));
    _requirePublication(epoch,fingerprint,mayDisplayUnsolicitedAds);final client=http.Client();final limit=field=='video'?8*1024*1024:4*1024*1024;
    try {
      final response=await client.send(request).timeout(const Duration(seconds:15));
      if(response.statusCode!=200||response.isRedirect||(response.contentLength??0)>limit)throw const FormatException('Creative unavailable');
      final bytes=<int>[];final stopwatch=Stopwatch()..start();
      await for(final chunk in response.stream.timeout(const Duration(seconds:10))){if(stopwatch.elapsed>const Duration(seconds:30)||bytes.length+chunk.length>limit)throw const FormatException('Creative exceeds limit');bytes.addAll(chunk);}
      _requirePublication(epoch,fingerprint,mayDisplayUnsolicitedAds);
      return Uint8List.fromList(bytes);
    } finally {client.close();}
  }
  static Future<Map<String,dynamic>> universityLeagueR105(int offset) async {
    final epoch=sessionGeneration;
    if(!canOpenCwic('connect/'))throw StateError('Verified campus access required.');
    final result=await _call('campus/university-league',method:'GET',query:{'offset':'$offset'});
    _requireEpoch(epoch);
    if(!canOpenCwic('connect/'))throw StateError('Campus access changed.');
    return result;
  }
  static Future<Map<String,dynamic>> sponsoredChallengesR70([Map<String,dynamic>? action,int offset=0]) async {
    final epoch=_sessionEpoch;
    final result=await _call('campus/sponsored-challenges',method:action==null?'GET':'POST',data:action,query:{'offset':'$offset'});
    _requireEpoch(epoch);
    final attempt=result['assessment']??result['coding_assessment'];
    if((attempt is Map&&attempt['protected']==true)||action?['action']=='finalist_ack')_setProtectedStudy(true);
    return result;
  }
  static Future<Map<String,dynamic>> merchantDirectoryR69() => _call('campus/student-deals', method:'GET');
  static Future<Map<String,dynamic>> studentDealsPromotionR69() => _call('campus/student-deals', data:{'action':'view_deals','visit':newIdempotencyKey()});
  static Future<Map<String,dynamic>> supportChatR182({int? ticket,int? before,Map<String,dynamic>? action,String? idempotencyKey}) async {
    final epoch=_sessionEpoch;await ensureOnline();_requireEpoch(epoch);
    final result=await _call('support-chat',method:action==null?'GET':'POST',data:action,
      query:action==null?{if(ticket!=null)'ticket':ticket.toString(),if(before!=null)'before':before.toString()}:null,idempotencyKey:idempotencyKey);
    _requireEpoch(epoch);return result;
  }
  static Future<Map<String,dynamic>> subscriptionDetails() => _call('subscription', method:'GET');
  static Future<Map<String,dynamic>> staffInvitationR178() => _call('staff-invitation',method:'GET');
  static Future<Map<String,dynamic>> respondStaffInvitationR178(int revision,bool accept) => _call('staff-invitation',data:{'revision':revision,'accept':accept});
  static Future<Map<String,dynamic>> fetchProfile() => _call('profile', method:'GET');
  static Future<Map<String,dynamic>> universityPreferenceM27A() => _call('university-preference', method:'GET');
  static Future<Map<String,dynamic>> setUniversityPreferenceM27A(int? id) async {
    final epoch=_sessionEpoch;
    final result=await _call('university-preference', method:'PATCH', data:{'university_id':id});
    _requireEpoch(epoch);
    _commercialTargetRevision++;
    remotePolicyChanges.value++;
    return result;
  }
  static Future<Map<String,dynamic>> profileSnapshotR96() => _call('profile', method:'GET',query:{'sync_version':'3'});
  static Future<Map<String,dynamic>> syncProfileR96(Map<String,dynamic> fields,String base) => _call('profile',method:'PATCH',query:{'sync_version':'3'},data:{...fields,'base_revision':base});
  static Future<Map<String,dynamic>> myInvitation() => _call('my-invitation', method:'GET');
  static Future<void> changePassword(String currentPassword, String newPassword) async {
    await _call('change-password', data:{'current_password':currentPassword,'new_password':newPassword});
  }

  static Future<void> submitSupportTicket(String category, String message) async {
    await _call('support-tickets', data: {'category': category, 'message': message});
  }
  static Future<void> saveProfile(Map<String,dynamic> profile) async { await _call('profile', method:'PATCH', data:profile); }
  static Future<List<dynamic>> syncRecords(List<Map<String,dynamic>> records) async {
    final result = await _call('academic-records', data:{'records':records});
    return (result['records'] as List?) ?? [];
  }
  static Future<Map<String,dynamic>> brainSyncR105(String slot, String action, {Map<String,dynamic>? value, int? revision, String? digest, List<String>? deletionWitnesses}) async {
    final epoch=sessionGeneration;
    if(!onlineAcademicTools || !remoteFeatureEnabled('academic_coach'))throw StateError('Academic access unavailable.');
    final result=await _call('academic/brain-sync',data:{'slot':slot,'action':action,'consent':true,if(action=='push')...{'value':value,'expected_revision':revision,'expected_digest':digest,'deletion_witnesses':?deletionWitnesses}});
    _requireEpoch(epoch);
    if(!onlineAcademicTools || !remoteFeatureEnabled('academic_coach'))throw StateError('Academic access changed.');
    return result;
  }
  static Future<Map<String,dynamic>> metadataSyncR98(String action,{String? cursor,List<Map<String,dynamic>>? changes,List<List<dynamic>>? witnesses}) =>
      _call('academic/metadata-sync',data:{'action':action,'metadata_version':3,'consent':true,'cursor':cursor,'changes':changes,'witnesses':?witnesses});
  static Future<Map<String,dynamic>> recoverAcademicPage(String? cursor) =>
      _call('academic-records', data:{'records':<Map<String,dynamic>>[],
        'recovery_version':1, 'cursor':cursor});
  static Future<void> uploadAcademicProgress(List<Map<String, dynamic>> days) async {
    if (days.isEmpty) return;
    await _call('academic-progress', data: {'days': days});
  }
  static Future<Map<String, dynamic>> academicProgressSnapshotR95() =>
      _call('academic-progress', method: 'GET');
  static Future<Map<String, dynamic>> syncAcademicProgressR95(List<Map<String, dynamic>> days) =>
      _call('academic-progress', data: {'version': 2, 'days': days});
  static Future<Map<String,dynamic>> progressDeltaR96([String? cursor]) =>
      _call('academic-progress',method:'GET',query:{'version':'3','cursor':?cursor});
  static Future<Map<String,dynamic>> progressWriteR96(List<Map<String,dynamic>> days) =>
      _call('academic-progress',data:{'version':3,'days':days});
  /// Campus Gigs always makes a fresh authenticated network request; jobs are never cached.
  static bool _gigsRights(String path,String method) {
    final p=Uri.parse(path).path;
    return (method=='POST' && RegExp(r'^jobs/[0-9]+/report/$').hasMatch(p)) || (method=='DELETE' && RegExp(r'^jobs/[0-9]+/(saved|application)/$').hasMatch(p));
  }
  static bool _cwicRights(String path,String method) {
    final p=Uri.parse(path).path;
    return (method=='POST' && RegExp(r'^(connect/[0-9]+/report|circles/[0-9]+/posts/[0-9]+/(report|block))/$').hasMatch(p)) || (method=='DELETE' && RegExp(r'^circles/[0-9]+/(membership|posts/[0-9]+/block)/$').hasMatch(p));
  }
  static Future<Map<String, dynamic>> gigs(String path,
      {String method = 'GET', Map<String, dynamic>? data}) async {
    final epoch = _sessionEpoch;
    await ensureOnline();
    _requireEpoch(epoch);
    final guarded=Uri.parse(path).path != 'access/' && !_gigsRights(path,method);
    var fingerprint=remoteAccessFingerprint;
    if (guarded && !canOpenPaidOnline) {
      throw const CampusAuthHttpException(403, 'Campus Gigs requires paid or complimentary access.');
    }
    Future<http.Response> send() async {
      final origin = ApiEndpointPolicy.validate(base, releaseMode: !kDebugMode);
      // Keep the query separate from the URI path. Uri.replace(path: ...) would
      // escape '?' and turn jobs/?section=general into a non-existent route.
      final endpoint = Uri.parse(path);
      if (endpoint.hasAuthority || endpoint.hasScheme || endpoint.path.startsWith('/') || endpoint.pathSegments.any((p) => p == '..' || p == '.')) throw const FormatException('Invalid feature path.');
      final uri = origin.replace(
        path: '/api/v1/gigs/${endpoint.path}',
        query: endpoint.hasQuery ? endpoint.query : null,
      );
      final request = http.Request(method, uri);
      request.followRedirects = false;
      request.headers.addAll(_headers);
      if (data != null) request.body = jsonEncode(data);
    final proofAccess = _access;
    if (proofAccess != null) request.headers.addAll(await CampusTrust.signedRequest(method, request.url, proofAccess, request.bodyBytes));
      _requireEpoch(epoch);
      if(guarded)_requirePublication(epoch,fingerprint,canOpenPaidOnline);
      return _sendBounded(request);
    }
    var attemptedAccess = _access;
    var response = await send();
    _requireEpoch(epoch);
    if (response.statusCode == 401 && _refresh != null) {
      await _refreshAfter(attemptedAccess);
      await loadMe();
      _requireEpoch(epoch);
      fingerprint=remoteAccessFingerprint;
      if (guarded && !canOpenPaidOnline) throw const CampusAuthHttpException(403, 'Campus Gigs requires paid or complimentary access.');
      attemptedAccess = _access;
      response = await send();
    }
    if (epoch != _sessionEpoch) throw const AuthSessionExpiredException();
    if (response.isRedirect) throw Exception('Unexpected server redirect.');
    if (response.statusCode == 401) {
      if (_access == attemptedAccess) {
        _pauseOnlinePublication(409);
        await _clearPremiumOffline();
      }
      throw const CampusAuthHttpException(409, 'Session awaiting verification. Please retry online.');
    }
    if (response.statusCode >= 400) {
      if(guarded && response.statusCode==403){try{await loadMe();}catch(_){} _requireEpoch(epoch);}
      String message = 'Feature request denied or unavailable.';
      try { final raw = jsonDecode(response.body); if (raw is Map && raw['detail'] is String && ((response.statusCode == 429 || response.statusCode == 426) || const ['Verified academic membership required','Study Circles is currently unavailable for this account.','Campus Connect access is unavailable'].contains(raw['detail']))) message = raw['detail'] as String; } catch (_) { /* Status remains available for recovery UI. */ }
      throw CampusAuthHttpException(response.statusCode, message);
    }
    final dynamic decoded;
    try { decoded = jsonDecode(response.body); }
    catch (_) { throw Exception('Unable to read Campus Gigs response.'); }
    if (decoded is! Map) throw Exception('Unexpected Campus Gigs response.');
    if(guarded) {
      _requirePublication(epoch,fingerprint,canOpenPaidOnline);
    } else if(!onlineSessionVerified)throw const CampusAuthHttpException(403,'Online access changed.');
    final result = Map<String, dynamic>.from(decoded);
    return result;
  }

  static Future<Map<String, dynamic>> cwic(String path,
      {String method = 'GET', Map<String, dynamic>? data}) async {
    if(path=='policies/')return legalPolicies(data:method=='POST'?data:null);
    if(path=='privacy/consents/'&&method=='POST')_privateConsentChanged();
    final epoch = _sessionEpoch;
    final logoutCleanup=_signingOut && path=='push/registration/' && method=='DELETE' && data==null && _access!=null;
    if(!logoutCleanup)await ensureOnline();
    _requireEpoch(epoch);
    final guarded=!logoutCleanup&&!_cwicRights(path,method);
    var fingerprint=remoteAccessFingerprint;
    if (guarded && !canOpenCwic(path)) throw const CampusAuthHttpException(403, 'This feature is unavailable for your current account.');
    Future<http.Response> send() async {
      final origin = ApiEndpointPolicy.validate(base, releaseMode: !kDebugMode);
      // Keep the query separate from the URI path. Uri.replace(path: ...) would
      // escape '?' and turn jobs/?section=general into a non-existent route.
      final endpoint = Uri.parse(path);
      if (endpoint.hasAuthority || endpoint.hasScheme || endpoint.path.startsWith('/') || endpoint.pathSegments.any((p) => p == '..' || p == '.')) throw const FormatException('Invalid feature path.');
      final uri = origin.replace(
        path: '/api/v1/cwic/${endpoint.path}',
        query: endpoint.hasQuery ? endpoint.query : null,
      );
      final request = http.Request(method, uri);
      request.followRedirects = false;
      request.headers.addAll(_headers);
      if (data != null) request.body = jsonEncode(data);
    final proofAccess = _access;
    if (proofAccess != null) request.headers.addAll(await CampusTrust.signedRequest(method, request.url, proofAccess, request.bodyBytes));
      _requireEpoch(epoch);
      if(guarded&&!canOpenCwic(path))throw const CampusAuthHttpException(403,'Access changed.');
      return _sendBounded(request);
    }
    var attemptedAccess = _access;
    var response = await send();
    _requireEpoch(epoch);
    if (response.statusCode == 401 && _refresh != null && !logoutCleanup) {
      await _refreshAfter(attemptedAccess);
      await loadMe();
      _requireEpoch(epoch);
      fingerprint=remoteAccessFingerprint;
      if (guarded && !canOpenCwic(path)) throw const CampusAuthHttpException(403, 'This feature is unavailable for your current account.');
      attemptedAccess = _access;
      response = await send();
    }
    if (epoch != _sessionEpoch) throw const AuthSessionExpiredException();
    if (response.isRedirect) throw Exception('Unexpected server redirect.');
    if(response.statusCode<400&&!logoutCleanup&&!onlineSessionVerified)throw const CampusAuthHttpException(403,'Online access changed.');
    if (response.statusCode == 204) {
      if(guarded&&!canOpenCwic(path))throw const CampusAuthHttpException(403,'Access changed.');
      return <String,dynamic>{};
    }
    if (response.statusCode == 401 && logoutCleanup)throw const AuthSessionExpiredException();
    if (response.statusCode == 401) {
      if (_access == attemptedAccess) {
        _pauseOnlinePublication(409);
        await _clearPremiumOffline();
      }
      throw const CampusAuthHttpException(409, 'Session awaiting verification. Please retry online.');
    }
    if (response.statusCode >= 400) {
      if(guarded && response.statusCode==403){try{await loadMe();}catch(_){} _requireEpoch(epoch);}
      String message = 'Feature request denied or unavailable.';
      try { final raw = jsonDecode(response.body); if (raw is Map && raw['detail'] is String && ((response.statusCode == 429 || response.statusCode == 426) || const ['Verified academic membership required','Study Circles is currently unavailable for this account.','Campus Connect access is unavailable'].contains(raw['detail']))) message = raw['detail'] as String; } catch (_) { /* Status remains available for recovery UI. */ }
      throw CampusAuthHttpException(response.statusCode, message);
    }
    final dynamic decoded;
    try { decoded = jsonDecode(response.body); }
    catch (_) { throw Exception('Unable to read Campus Walk online services response.'); }
    if (decoded is! Map) throw Exception('Unexpected Campus Walk online services response.');
    // Account-owned recovery and explicitly permitted safety operations are not tier-gated.
    if(guarded&&!canOpenCwic(path))throw const CampusAuthHttpException(403,'Access changed.');
    if(guarded&&!const {'privacy','policies','push','notifications'}.contains(Uri.parse(path).pathSegments.first))_requirePublication(epoch,fingerprint,canOpenCwic(path));
    final result = Map<String, dynamic>.from(decoded);
    return result;
  }

  static Future<void> logout() async {
    beginSignOut();
    final pending = _refreshing;
    if (pending != null) { try { await pending; } catch (_) {} }
    try { await CampusPush054.disable(); }
    finally {
      try {
        if (CampusTrust.enabled && _refresh != null) {
          try { final raw=_refresh!; await _call('trust/logout-refresh',data:{'refresh':raw,...await _proof('logout',binding:await CampusTrust.digest(utf8.encode(raw)))}); } catch (_) { if(_access!=null){try{await _call('trust/logout');}catch(_){/* Offline signout cannot confirm server revocation. */}} }
        } else if (CampusTrust.enabled && _access != null) {
          try { await _call('trust/logout'); } catch (_) { /* Local signout still required. */ }
        } else if (!CampusTrust.enabled && _refresh != null) {
          try { await _call('logout', data: {'refresh': _refresh}); } catch (_) { /* Offline signout cannot confirm server revocation. */ }
        }
      } finally {
        try { await _invalidateAuthorization(); } finally { _signingOut=false; }
      }
    }
  }
}
