import 'dart:convert';
import '../core/biometric_presentation056.dart';
import 'dart:math';
import 'package:flutter/services.dart';
import 'package:cryptography/cryptography.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:google_sign_in/google_sign_in.dart';
import 'package:sign_in_with_apple/sign_in_with_apple.dart';

/// Software-backed device identity. Does not claim hardware attestation.
class CampusTrust {
  static const nativeKey = bool.fromEnvironment('CW_NATIVE_DEVICE_KEY');
  static const androidAttestation = bool.fromEnvironment('CW_ANDROID_KEY_ATTESTATION');
  static bool get usesAndroidAttestation => nativeKey && androidAttestation && defaultTargetPlatform==TargetPlatform.android;
  static const integrityEnabled = bool.fromEnvironment('CW_APP_INTEGRITY');
  static const requestProof = bool.fromEnvironment('CW_REQUEST_PROOF');
  static const _native = MethodChannel('campuswalk/device054');
  static const configured = bool.fromEnvironment('CW_TRUST_CLIENT');
  static const googleClient = String.fromEnvironment('CW_GOOGLE_SERVER_CLIENT_ID');
  static const appleEnabled = bool.fromEnvironment('CW_APPLE_SIGN_IN');
  static const browserGoogle = bool.fromEnvironment('CW_BROWSER_GOOGLE');
  static const browserApple = bool.fromEnvironment('CW_BROWSER_APPLE');
  static bool browserProvider(String provider) => (provider=='google' && browserGoogle && defaultTargetPlatform==TargetPlatform.iOS) || (provider=='apple' && browserApple && defaultTargetPlatform==TargetPlatform.android);
  static const keyId = String.fromEnvironment('CW_ENTITLEMENT_KEY_ID');
  static const publicKey = String.fromEnvironment('CW_ENTITLEMENT_PUBLIC_KEY');
  static const publicKeys = String.fromEnvironment('CW_ENTITLEMENT_PUBLIC_KEYS');
  static const minVersion = int.fromEnvironment('CW_ENTITLEMENT_MIN_VERSION', defaultValue: 1);
  static const _store = FlutterSecureStorage();
  static final _ed = Ed25519();
  static Future<SimpleKeyPair>? _pair;
  static bool _googleInitialized = false;
  static bool get localBiometrics => !kIsWeb && (defaultTargetPlatform == TargetPlatform.android || defaultTargetPlatform == TargetPlatform.iOS);
  static bool get enabled => configured && localBiometrics;
  static bool get googleAvailable => enabled && (googleClient.isNotEmpty || browserProvider('google'));
  static bool get appleAvailable => enabled && appleEnabled && (defaultTargetPlatform == TargetPlatform.iOS || browserProvider('apple'));
  static String b64(List<int> raw) => base64UrlEncode(raw).replaceAll('=', '');
  static List<int> unb64(String raw) => base64Url.decode(base64Url.normalize(raw));
  static Future<String> digest(List<int> data) async => (await Sha256().hash(data)).bytes.map((n)=>n.toRadixString(16).padLeft(2,'0')).join();
  static Future<SimpleKeyPair> _load() async {
    final saved=await _store.read(key:'cw52_device_seed');
    if (saved!=null) return _ed.newKeyPairFromSeed(unb64(saved));
    final pair=await _ed.newKeyPair();
    await _store.write(key:'cw52_device_seed',value:b64(await pair.extractPrivateKeyBytes()));
    return pair;
  }
  static Future<SimpleKeyPair> pair() => _pair ??= _load();
  static Future<String> devicePublic() async {
    if (nativeKey) {
      final result = await _native.invokeMethod<String>(usesAndroidAttestation?'attestedPublicKey':'publicKey');
      if (result == null || !result.startsWith('p256:') || unb64(result.substring(5)).length != 65) throw StateError('Invalid native device key');
      return result;
    }
    return b64((await (await pair()).extractPublicKey()).bytes);
  }
  static Future<String> deviceId() async {
    final pub = await devicePublic();
    return digest(pub.startsWith('p256:') ? [...utf8.encode('p256:'), ...unb64(pub.substring(5))] : unb64(pub));
  }
  static Future<String> _sign(List<int> message) async {
    if (nativeKey) {
      final signature = await _native.invokeMethod<Uint8List>(usesAndroidAttestation?'attestedSign':'sign', Uint8List.fromList(message));
      if (signature == null || signature.isEmpty) throw StateError('Native signature unavailable');
      return b64(signature);
    }
    return b64((await _ed.sign(message,keyPair:await pair())).bytes);
  }
  static Future<String> _aliasSlot(String email) async => 'cw055g_alias_${usesAndroidAttestation ? 'attested' : 'standard'}_${await digest(utf8.encode(email.trim().toLowerCase()))}';
  static Future<void> rememberAccountKey(String email) async {
    if(!enabled || !nativeKey || email.trim().isEmpty)return;
    final alias=await _native.invokeMethod<String>('currentKeyAlias',usesAndroidAttestation);
    if(alias!=null && alias.isNotEmpty){
      final slot=await _aliasSlot(email);
      final prior=await _store.read(key:slot);
      if(prior!=null && prior!=alias && _generatedAlias(prior)) {
        final history=await obsoleteAliases(email);
        if(!history.contains(prior)) {
          history.add(prior);
          await _store.write(key:'${slot}_obsolete',value:jsonEncode(history));
        }
      }
      await _store.write(key:slot,value:alias);
      await _store.write(key:'cw055g_session_alias',value:alias);
    }
  }
  static bool _generatedAlias(String alias)=>RegExp(r'^campuswalk_055f_[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$').hasMatch(alias);
  static Future<List<String>> obsoleteAliases(String email) async {
    if(!enabled || !nativeKey || email.trim().isEmpty)return [];
    final slot=await _aliasSlot(email);
    final raw=await _store.read(key:'${slot}_obsolete');
    if(raw==null)return [];
    final parsed=jsonDecode(raw);
    if(parsed is! List)throw StateError('Invalid saved key history');
    return parsed.whereType<String>().where(_generatedAlias).toSet().toList();
  }
  static Future<bool> hasRememberedKey(String email) async => enabled && nativeKey && email.trim().isNotEmpty && await _store.read(key:await _aliasSlot(email))!=null;
  static Future<void> retireObsoleteAlias(String email,String alias,Future<void> Function() authorize) async {
    if(!enabled || !nativeKey || !_generatedAlias(alias))throw StateError('Only an obsolete generated native key may be removed');
    final slot=await _aliasSlot(email);
    final history=await obsoleteAliases(email);
    final original=await _native.invokeMethod<String>('currentKeyAlias',usesAndroidAttestation);
    if(original==null || original==alias || !history.contains(alias) || await _store.read(key:'cw055g_session_alias')!=null)throw StateError('Sign out first and retain the current device key');
    if(await _native.invokeMethod<bool>('selectKeyAlias',{'alias':alias,'attested':usesAndroidAttestation})!=true)throw StateError('Obsolete key unavailable');
    try{await authorize();}finally{
      if(await _native.invokeMethod<bool>('selectKeyAlias',{'alias':original,'attested':usesAndroidAttestation})!=true)throw StateError('Unable to restore the active key; no local key removed');
    }
    if(await _native.invokeMethod<bool>('deleteInactiveAlias',alias)!=true)throw StateError('Native cleanup unavailable');
    history.remove(alias);
    await _store.write(key:'${slot}_obsolete',value:jsonEncode(history));
    // Every account registration has already been revoked on the server.
    // Remove stale local mappings to the retired alias, not any account data.
    final mappings=await _store.readAll();
    for(final entry in mappings.entries) {
      if(entry.key.startsWith('cw055g_alias_') && !entry.key.endsWith('_obsolete') && entry.value==alias) {
        await _store.delete(key:entry.key);
      }
    }
  }
  // Persist the selected device key for a server-accepted pending session.
  // Account/email mappings still require the verified profile below the login gate.
  static Future<void> rememberSessionKey() async {
    if(!enabled || !nativeKey)return;
    final alias=await _native.invokeMethod<String>('currentKeyAlias',usesAndroidAttestation);
    if(alias==null || alias.isEmpty)throw StateError('Current session key unavailable');
    await _store.write(key:'cw055g_session_alias',value:alias);
  }
  static Future<void> selectSavedSessionKey() async {
    if(!enabled || !nativeKey)return;
    final alias=await _store.read(key:'cw055g_session_alias');
    if(alias==null)return;
    await cancelPendingReplacement();
    if(await _native.invokeMethod<bool>('selectKeyAlias',{'alias':alias,'attested':usesAndroidAttestation})!=true)throw StateError('Saved session key unavailable');
  }
  static Future<void> clearSavedSessionKey() async {
    if(enabled && nativeKey)await _store.delete(key:'cw055g_session_alias');
  }
  static Future<void> cancelPendingReplacement() async {
    if(enabled && nativeKey)await _native.invokeMethod<bool>('cancelKeyReplacement',usesAndroidAttestation);
  }
  static Future<bool> selectAccountKey(String email) async {
    if(!enabled || !nativeKey || email.trim().isEmpty)return false;
    final alias=await _store.read(key:await _aliasSlot(email));
    if(alias==null)return false;
    return await _native.invokeMethod<bool>('selectKeyAlias',{'alias':alias,'attested':usesAndroidAttestation})==true;
  }
  static Future<void> beginKeyReplacement() async {
    if(!enabled || !nativeKey)throw StateError('Native key replacement is unavailable');
    await _native.invokeMethod<bool>('beginKeyReplacement',usesAndroidAttestation);
  }
  static Future<void> completeKeyReplacement() async {
    if(enabled && nativeKey)await _native.invokeMethod<bool>('completeKeyReplacement',usesAndroidAttestation);
  }
  static Future<Map<String,dynamic>> prepareAndroidAttestation(String nonce) async {
    final evidence=await _native.invokeMapMethod<String,dynamic>('attestedPrepare',nonce);
    if(evidence==null)throw StateError('Android hardware attestation unavailable');
    final key=await deviceId();
    final signature=await _sign(utf8.encode('CampusWalk/android-key/v1\n$nonce\n$key'));
    return {...evidence,'nonce':nonce,'signature':signature};
  }
  static Future<Map<String,dynamic>> proof(String purpose,String nonce,{String binding=''}) async {
    final pub=await devicePublic(); final key=await deviceId();
    final message=utf8.encode('CampusWalk/device/v1\n$purpose\n$nonce\n$key\n$binding');
    return {'public_key':pub,'nonce':nonce,'signature':await _sign(message)};
  }
  static Future<Map<String,String>> signedRequest(String method, Uri uri, String access, List<int> body) async {
    if (!enabled || !requestProof) return {};
    final rng=Random.secure(); final nonce=b64(List<int>.generate(16,(_)=>rng.nextInt(256)));
    final stamp=(DateTime.now().toUtc().millisecondsSinceEpoch~/1000).toString();
    final target=uri.path+(uri.hasQuery?'?${uri.query}':'');
    final message=utf8.encode('CampusWalk/request/v1\n$method\n$target\n${await digest(utf8.encode(access))}\n${await digest(body)}\n$nonce\n$stamp');
    return {'X-CW-Nonce':nonce,'X-CW-Timestamp':stamp,'X-CW-Signature':await _sign(message)};
  }
  // Monotonic secure floors are serialized within the app isolate so a late
  // verification cannot lower a floor observed by another request.
  static Future<void> _floorTail=Future<void>.value();
  static Future<bool> _advanceFloor(String key,int value,{bool rejectOlder=false}) {
    final result=_floorTail.then((_)async{
      final raw=await _store.read(key:key);
      final prior=raw==null?0:int.tryParse(raw);
      if(prior==null||prior<0)throw StateError('Invalid secure authority floor');
      if(value<prior)return !rejectOlder;
      if(value>prior)await _store.write(key:key,value:value.toString());
      return true;
    });
    _floorTail=result.then<void>((_) {},onError:(Object _,StackTrace _){});
    return result;
  }
  static Future<bool> recordEntitlementVersion(String account,int version,{bool rejectOlder=false}) =>
      account.isEmpty||version<minVersion?Future.value(false):_advanceFloor('cw55e_version_$account',version,rejectOlder:rejectOlder);
  static Future<bool> checkClockFloor(DateTime observed) => _advanceFloor('cw52_clock_floor',observed.toUtc().millisecondsSinceEpoch~/1000,rejectOlder:true);
  static Future<bool> recordQuotaPolicy(String account,int revision) => _advanceFloor('cw120_quota_policy_$account',revision);
  static Future<DateTime?> verify(String? token,String account,{String requiredScope='academics',int? expectedVersion}) async {
    if (token==null || token.length>8192 || (publicKeys.isEmpty && (keyId.isEmpty || publicKey.isEmpty))) return null;
    try {
      final parts=token.split('.'); if(parts.length!=2)return null;
      final bytes=unb64(parts[0]); final signature=unb64(parts[1]);
      if(b64(bytes)!=parts[0]||b64(signature)!=parts[1]||signature.length!=64)return null;
      final data=jsonDecode(utf8.decode(bytes));
      final device=await deviceId();
      const fields={'account','device_key_id','scope','issued_at','expires_at','entitlement_version','key_id'};
      if(data is! Map || data.length!=fields.length || !data.keys.every(fields.contains) || data['account']!=account || data['device_key_id']!=device || data['scope'] is! List)return null;
      for(final k in ['account','device_key_id','key_id']){final v=data[k];if(v is! String||v.isEmpty||v.length>160)return null;}
      final scopes=data['scope'] as List;
      if(scopes.isEmpty||scopes.any((s)=>s is! String||s.isEmpty||s.length>80)||!scopes.contains(requiredScope))return null;
      final sorted=scopes.cast<String>().toSet().toList()..sort();
      if(!listEquals(sorted,scopes))return null;
      final ring=publicKeys.isEmpty ? <String,dynamic>{keyId:publicKey} : jsonDecode(publicKeys);
      if(ring is! Map || ring.length>8 || ring[data['key_id']] is! String)return null;
      final pinned=unb64(ring[data['key_id']] as String);
      if(pinned.length!=32 || !await _ed.verify(bytes,signature:Signature(signature,publicKey:SimplePublicKey(pinned,type:KeyPairType.ed25519))))return null;
      final version=data['entitlement_version'];
      if(version is! int || version<minVersion || (expectedVersion!=null && version!=expectedVersion))return null;
      final issued=data['issued_at'];final expiry=data['expires_at'];
      if(issued is! int || expiry is! int || issued<0 || expiry<=issued || expiry-issued>172800)return null;
      // Ensure the currently bound signing key is usable, not just its public label.
      final random=Random.secure();
      final possession=await _sign([...utf8.encode('CampusWalk/offline-possession/v1\n'),...List<int>.generate(32,(_)=>random.nextInt(256))]);
      if(possession.isEmpty||await deviceId()!=device)return null;
      final now=DateTime.now().toUtc().millisecondsSinceEpoch~/1000;
      if(now<issued || now>=expiry)return null;
      if(!await recordEntitlementVersion(account,version,rejectOlder:true))return null;
      if(!await _advanceFloor('cw52_clock_floor',now,rejectOlder:true)||await deviceId()!=device)return null;
      return DateTime.fromMillisecondsSinceEpoch(expiry*1000,isUtc:true);
    } catch (_) { return null; }
  }
  static Future<bool> verifyFreeLocalIdentity(String? expectedDevice) async {
    if (expectedDevice == null || expectedDevice.isEmpty) return false;
    try {
      if (await deviceId() != expectedDevice) return false;
      final random = Random.secure();
      final proof = await _sign([...utf8.encode('CampusWalk/free-local-possession/v1\n'), ...List<int>.generate(32, (_) => random.nextInt(256))]);
      if (proof.isEmpty) return false;
      // Key possession and secure account binding establish Free ownership.
      // The clock floor remains mandatory for signed premium verification.
      return await deviceId()==expectedDevice;
    } catch (_) { return false; }
  }
  static Future<void> recordClockFloor(DateTime observed) async {
    final now=observed.toUtc().millisecondsSinceEpoch~/1000;
    await _advanceFloor('cw52_clock_floor',now);
  }
  static Future<void> saveCertificate(String? cert) async {
    if(cert==null){await _store.delete(key:'cw52_certificate');return;}
    await _store.write(key:'cw52_certificate',value:cert);
  }
  static Future<String?> readCertificate()=>_store.read(key:'cw52_certificate');
  static Future<bool> biometricAvailable() async {
    if (!localBiometrics) return false;
    try { return await _native.invokeMethod<bool>('vaultAvailable') == true; }
    catch (_) { return false; }
  }
  // This is only a display hint. Never substitute it for vaultAvailable or vaultRead.
  static Future<BiometricKind056> biometricKind() async {
    if (!localBiometrics) return BiometricKind056.generic;
    try {
      final kind = await _native.invokeMethod<String>('vaultBiometricKind');
      return biometricKind056(defaultTargetPlatform, kind);
    } catch (_) { return BiometricKind056.generic; }
  }
  static String _choiceKey(String id) => 'cw056_biometric_choice_$id';
  static Future<String?> biometricChoice(String id) => _store.read(key: _choiceKey(id));
  static Future<void> declineBiometric(String id) async {
    if (await biometricEnabled() && await biometricOwner() == id) return;
    await _store.write(key: _choiceKey(id), value: 'declined');
  }
  static Future<bool> sessionStorageBlocked() async => (await _store.read(key:'cw056_session_blocked')) == '1';
  static Future<void> markSessionReady() => _store.delete(key:'cw056_session_blocked');
  // Legacy marker remains authoritative until its credential is cleared or bound.
  static Future<bool> biometricEnabled() async => (await _store.read(key:'cw52_biometric'))=='1';
  static Future<String?> biometricOwner() => _store.read(key: 'cw056_biometric_owner');
  static Future<void> writeVault(String token) async {
    if (await _native.invokeMethod<bool>('vaultWrite',token) != true) {
      throw StateError('Protected session could not be saved.');
    }
  }
  static Future<String?> readVault()=>_native.invokeMethod<String>('vaultRead');
  static Future<void> clearVault() async {
    if(await _native.invokeMethod<bool>('vaultClear') != true) throw StateError('Protected session could not be cleared.');
  }
  static Future<void> bindProtectedSession(String id) async {
    await _store.write(key:'cw056_session_blocked',value:'1');
    await _store.write(key:_choiceKey(id),value:'enabled');
    await _store.write(key:'cw056_biometric_owner',value:id);
    await _store.write(key:'cw52_biometric',value:'1');
    await _store.delete(key:'campusos_refresh');
    await markSessionReady();
  }
  // Called only with a server-verified refresh token. A single native cryptographic
  // prompt proves that the new vault can actually be decrypted before committing.
  static Future<void> enableBiometric(String id, String token) async {
    if (!await biometricAvailable()) throw StateError('Set up supported biometrics in your phone settings first.');
    if (await biometricEnabled()) {
      if (await biometricOwner() != id) throw StateError('Sign in again before changing biometric protection.');
      return;
    }
    await clearVault();
    try {
      await writeVault(token);
      if (await readVault() != token) throw StateError('Biometric verification was not completed.');
      await bindProtectedSession(id);
    } catch (_) {
      // Do not remove an ordinary credential unless protection was committed.
      if (!await biometricEnabled()) await clearVault();
      rethrow;
    }
  }
  static Future<void> disableBiometric(String id, String token) async {
    if (await biometricEnabled()) {
      if (await biometricOwner() != id || await readVault() != token) {
        throw StateError('Sign in again before changing biometric protection.');
      }
    }
    // Store only in the existing platform secure storage, never preferences.
    await clearProtectedSession();
    await _store.write(key:'campusos_refresh',value:token);
    await declineBiometric(id);
    await markSessionReady();
  }
  // Logout/account change removes the active credential but not account-specific consent.
  static Future<void> clearProtectedSession() async {
    // Tombstone first: an interrupted cleanup must not restore the old session.
    await _store.write(key:'cw056_session_blocked',value:'1');
    await _store.delete(key:'campusos_refresh');
    await _store.delete(key:'campusos_refresh_rotation_r204');
    if (await biometricEnabled()) {
      try { await clearVault(); }
      catch (_) { /* Old native ciphertext stays unreachable; later enrollment clears it before use. */ }
    }
    await _store.delete(key:'cw056_biometric_owner');
    await _store.delete(key:'cw52_biometric');
  }
  // A verified password/provider login never requires a second biometric prompt.
  // Previously opted-in accounts can save a new protected token, but failure
  // leaves no remembered session; it must never fall back to an ordinary token.
  static Future<void> savePreviouslyProtected(String id, String token) async {
    if (!await biometricAvailable()) throw StateError('Biometric protection is unavailable.');
    await clearVault();
    try {
      await writeVault(token);
      await bindProtectedSession(id);
    } catch (_) {
      await clearProtectedSession();
      rethrow;
    }
  }
  static Future<Map<String,dynamic>> attest(Map<String,dynamic> challenge) async {
    final nonce=challenge['nonce'] as String;
    final binding=challenge['binding'] as String;
    final raw=unb64(binding);
    final hex=raw.map((v)=>v.toRadixString(16).padLeft(2,'0')).join();
    if(challenge['distribution']=='private-hardware') {
      if(!usesAndroidAttestation)throw StateError('This deployment requires an Android hardware-attested key');
      return {...await proof('integrity',nonce,binding:hex),'provider':'private-key'};
    }
    final evidence=await _native.invokeMapMethod<String,dynamic>('integrity',{
      'binding':binding,'apple_key_id':challenge['apple_key_id'],
    });
    if(evidence==null)throw StateError('Application integrity unavailable');
    return {...await proof('integrity',nonce,binding:hex),...evidence};
  }
  static String browserSecret() {
    final random=Random.secure();return b64(List<int>.generate(32,(_)=>random.nextInt(256)));
  }
  static Future<Map<String,dynamic>> browserProof(String action,String provider,String nonce,String secret) async {
    final key=await deviceId();final public=await devicePublic();final hash=await digest(utf8.encode(secret));
    final bytes=utf8.encode('CampusWalk/browser/v1\n$action\n$provider\n$nonce\n$key\n$hash');
    return {'provider':provider,'nonce':nonce,'public_key':public,'poll_secret':secret,'signature':await _sign(bytes)};
  }
  static Future<String> providerToken(String provider,String nonce) async {
    if(provider=='apple' && appleAvailable){
      final credential=await SignInWithApple.getAppleIDCredential(scopes:[AppleIDAuthorizationScopes.email],nonce:nonce);
      if(credential.identityToken==null)throw StateError('No Apple identity token');
      return credential.identityToken!;
    }
    if(provider=='google' && googleAvailable){
      if(defaultTargetPlatform==TargetPlatform.android){
        final token=await _native.invokeMethod<String>('googleToken',{'nonce':nonce,'client_id':googleClient});
        if(token==null || token.isEmpty)throw StateError('No Google identity token');
        return token;
      }
      // The plugin only permits one initialize per process. Never reuse a nonce.
      if(_googleInitialized)throw StateError('Restart Campus Walk before retrying Google authentication.');
      _googleInitialized=true;
      await GoogleSignIn.instance.initialize(serverClientId:googleClient,nonce:nonce);
      final user=await GoogleSignIn.instance.authenticate();
      final token=user.authentication.idToken;
      if(token==null)throw StateError('No Google identity token');
      return token;
    }
    throw StateError('Provider unavailable on this device');
  }
}
