import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'dart:convert';
import 'trust052.dart';

class SessionStorage {
  SessionStorage._();
  static const _storage = FlutterSecureStorage();
  static Future<void> writeRefresh(String? token) async {
    if (await CampusTrust.biometricEnabled()) {
      if (token == null) { await clearRefresh(); return; }
      if (await CampusTrust.sessionStorageBlocked()) throw StateError('Protected session requires sign-in.');
      await CampusTrust.writeVault(token);
      await _storage.delete(key:'campusos_refresh');
      return;
    }
    if (token == null) {
      await _storage.delete(key: 'campusos_refresh');
    } else {
      await _storage.write(key: 'campusos_refresh', value: token);
      await CampusTrust.markSessionReady();
    }
  }
  static Future<String?> readRefresh() async {
    if (await CampusTrust.sessionStorageBlocked()) return null;
    if(await CampusTrust.biometricEnabled())return CampusTrust.readVault();
    return _storage.read(key:'campusos_refresh');
  }
  static Future<void> clearRefresh() async {
    await CampusTrust.clearProtectedSession();
    await clearRotation();
  }
  static const _rotationKey='campusos_refresh_rotation_r204';
  static Future<Map<String,dynamic>?> _readRotation() async {
    if(await CampusTrust.sessionStorageBlocked())return null;
    final raw=await _storage.read(key:_rotationKey);
    if(raw==null)return null;
    try{return Map<String,dynamic>.from(jsonDecode(raw) as Map);}catch(_){return null;}
  }
  static Future<void> clearRotation()=>_storage.delete(key:_rotationKey);
  static Future<String> rotationOperation(String refresh) async {
    final digest=await CampusTrust.digest(utf8.encode(refresh));
    final pending=await _readRotation();
    if(pending?['old_digest']==digest && pending?['operation'] is String)return pending!['operation'] as String;
    return CampusTrust.browserSecret();
  }
  // Persist only after obtaining a valid challenge, immediately before the POST.
  // A fully offline startup must not invalidate a still-valid signed grant.
  static Future<void> beginRotation(String refresh,String operation) async {
    final digest=await CampusTrust.digest(utf8.encode(refresh));
    final pending=await _readRotation();
    if(pending?['old_digest']==digest){
      if(pending?['operation']!=operation)throw StateError('Different renewal operation pending');
      return;
    }
    final witness=await readVerifiedAccount(refresh:refresh);
    await _storage.write(key:_rotationKey,value:jsonEncode({'old_digest':digest,'operation':operation,'witness':witness}));
  }
  static Future<void> prepareRotation(String old,String next,String operation) async {
    final pending=await _readRotation();
    if(pending==null || pending['operation']!=operation || pending['old_digest']!=await CampusTrust.digest(utf8.encode(old)))throw StateError('Renewal journal unavailable');
    pending['next_digest']=await CampusTrust.digest(utf8.encode(next));
    await _storage.write(key:_rotationKey,value:jsonEncode(pending));
  }
  static const _boundKey='campusos_offline_bound_r204';
  // One secure record binds the last online projection to the actual credential
  // and certificate. No legacy snapshot alone can authorize offline features.
  static Future<void> writeVerifiedAccount(Map<String, dynamic> account, {required String refresh, required String? certificate, required DateTime verifiedAt}) async {
    final record=jsonEncode({
      'account': account, 'verified_at': verifiedAt.toUtc().toIso8601String(),
      'refresh_digest': await CampusTrust.digest(utf8.encode(refresh)),
      'certificate_digest': certificate==null?null:await CampusTrust.digest(utf8.encode(certificate)),
      'binding_version': 1,
    });
    // Commit data and witness together in the existing OS-backed store.
    // Once this key exists, legacy split records can never override it.
    await _storage.write(key:_boundKey,value:jsonEncode({'record':record,'digest':await CampusTrust.digest(utf8.encode(record))}));
    await _storage.delete(key:'campusos_offline_witness');
    await _storage.delete(key:'campusos_offline_account');
  }
  static Future<Map<String, dynamic>?> readVerifiedAccount({String? refresh}) async {
    if(await CampusTrust.sessionStorageBlocked())return null;
    final bound=await _storage.read(key:_boundKey);
    if(bound=='revoked')return null;
    if(refresh!=null){
      final pending=await _readRotation();
      final digest=await CampusTrust.digest(utf8.encode(refresh));
      if(pending!=null && (pending['old_digest']==digest || pending['next_digest']==digest)){
        final witness=pending['witness'];
        if(witness is! Map || witness['binding_version']!=1 || witness['refresh_digest']!=pending['old_digest'])return null;
        // An uncertain rotation may recover ownership but never premium.
        return {...Map<String,dynamic>.from(witness),'refresh_digest':digest,'certificate_digest':null};
      }
    }
    if(bound!=null){
      try {
        final envelope=jsonDecode(bound);
        final raw=envelope['record'];
        if(raw is! String || envelope['digest']!=await CampusTrust.digest(utf8.encode(raw)))return null;
        return Map<String,dynamic>.from(jsonDecode(raw) as Map);
      }catch(_){return null;}
    }
    // One-way migration: old split records are accepted only before the new
    // record or explicit tombstone is present, and still require their digest.
    final raw = await _storage.read(key: 'campusos_offline_account');
    if (raw == null || await _storage.read(key:'campusos_offline_witness') != await CampusTrust.digest(utf8.encode(raw))) return null;
    try { return Map<String, dynamic>.from(jsonDecode(raw) as Map); }
    catch (_) { return null; }
  }
  static Future<void> clearVerifiedAccount() async {
    await _storage.write(key:_boundKey,value:'revoked');
    await clearRotation();
    await _storage.delete(key:'campusos_offline_witness');
    await _storage.delete(key:'campusos_offline_account');
  }
}
