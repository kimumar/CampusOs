import 'dart:convert';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'auth_api.dart';
import 'private_recovery_r123.dart';
import 'academic_revision_cache_r98.dart';

/// Private, local, account-bound M02 records. Never used as reward/payment evidence.
class AcademicM02Storage {
  AcademicM02Storage._();
  static Future<Box<dynamic>>? _opening;
  static Future<Box<dynamic>> _box() async {
    try {
      final box=await (_opening ??= Hive.openBox<dynamic>('campus_academic_m02_v1'));
      if(box.isOpen)return box;
      _opening=null;
      return await (_opening ??= Hive.openBox<dynamic>('campus_academic_m02_v1'));
    }
    catch (_) {_opening=null;rethrow;}
  }

  static Future<void> initialize() async {await _box();if(AccountScope.active)await PrivateRecoveryR123.readPortable(AccountScope.id,AccountScope.generation);}
  static Map<String,dynamic> _project(String record,Map raw,Map privacy,String owner)=>(record=='bank'||PrivateRecoveryR123.revisionSlots.containsKey(record))?PrivateRecoveryR123.projectPortable(record,raw,privacy,owner:owner):Map<String,dynamic>.from(raw);

  static Map<String,dynamic> cached(String record, int epoch) {
    requireAccess(epoch);
    if (!Hive.isBoxOpen('campus_academic_m02_v1')) return {};
    final raw=Hive.box<dynamic>('campus_academic_m02_v1').get(AccountScope.key('m02::$record'));
    if(raw is! Map)return {};
    if(record!='bank'&&!PrivateRecoveryR123.revisionSlots.containsKey(record))return Map<String,dynamic>.from(raw);
    try{return _project(record,raw,PrivateRecoveryR123.cachedPortable(AccountScope.id,AccountScope.generation),AccountScope.id);}catch(_){return {};}
  }

  static void requireAccess(int epoch) {
    if (epoch != AuthApi.sessionGeneration || !AuthApi.hasAcademicIntelligence) {
      throw StateError('Academic Intelligence access changed. Reopen this feature.');
    }
  }

  static Future<Map<String,dynamic>> read(String record, int epoch) async {
    requireAccess(epoch);
    final key = AccountScope.key('m02::$record');
    final box = await _box();
    requireAccess(epoch);
    final raw = box.get(key);
    if(raw is! Map)return {};
    if(record!='bank'&&!PrivateRecoveryR123.revisionSlots.containsKey(record))return Map<String,dynamic>.from(raw);
    final owner=AccountScope.id,generation=AccountScope.generation,privacy=await PrivateRecoveryR123.readPortable(AccountScope.id,AccountScope.generation);requireAccess(epoch);PrivateRecoveryR123.check(owner,generation);
    final fresh=box.get(key);return fresh is Map?_project(record,fresh,privacy,owner):{};
  }

  // Compare the full private record just before replacement. A recovery request
  // must never overwrite an exam plan edited while its HTTP request was running.
  static Future<bool> replaceIfCurrent(String record, Map<String,dynamic> expected, Map<String,dynamic> next, int epoch, {bool allowAbsent=false,bool Function()? guard,Map<String,dynamic>? Function()? compute}) => PrivateRecoveryR123.serial(()async {
    requireAccess(epoch);
    final key=AccountScope.key('m02::$record');
    final box=await _box();requireAccess(epoch);
    if(guard!=null&&!guard())return false;
    final owner=AccountScope.id,generation=AccountScope.generation;
    final privacy=(record=='bank'||PrivateRecoveryR123.revisionSlots.containsKey(record))?await PrivateRecoveryR123.readPortable(owner,generation):<String,dynamic>{};requireAccess(epoch);PrivateRecoveryR123.check(owner,generation);
    final stored=box.get(key),raw=stored is Map?_project(record,stored,privacy,owner):stored;
    if(!(allowAbsent&&raw==null&&expected.isEmpty)&&(raw is! Map || jsonEncode(raw)!=jsonEncode(expected)))return false;
    // For a derived plan, evaluate current evidence synchronously only after
    // the expected record and optional dependency guard have been checked.
    final replacement=compute==null?next:compute();
    if(replacement==null)return false;
    if(record=='bank'&&!PrivateRecoveryR123.same(replacement,_project(record,replacement,privacy,owner)))return false;
    if(raw is Map && jsonEncode(raw)==jsonEncode(replacement))return true;
    if(PrivateRecoveryR123.revisionSlots.containsKey(record)){
      final owner=AccountScope.id,generation=AccountScope.generation;
      await PrivateRecoveryR123.recordPortableChange(owner,generation,record,expected,replacement);requireAccess(epoch);PrivateRecoveryR123.check(owner,generation);
      if(guard!=null&&!guard())return false;
      final fresh=box.get(key);if(!(allowAbsent&&fresh==null&&expected.isEmpty)&&(fresh is! Map||jsonEncode(fresh)!=jsonEncode(stored)))return false;
      if(compute!=null){final checked=compute();if(checked==null||jsonEncode(checked)!=jsonEncode(replacement))return false;}
      AcademicRevisionCacheR98.clear();
    }
    await box.put(key,replacement);await box.flush();requireAccess(epoch);return true;
  });

  static Future<void> write(String record, Map<String,dynamic> value, int epoch) => PrivateRecoveryR123.serial(()async {
    requireAccess(epoch);
    final key = AccountScope.key('m02::$record');
    final box = await _box();
    requireAccess(epoch);
    final owner=AccountScope.id,generation=AccountScope.generation;
    final privacy=(record=='bank'||PrivateRecoveryR123.revisionSlots.containsKey(record))?await PrivateRecoveryR123.readPortable(owner,generation):<String,dynamic>{};requireAccess(epoch);PrivateRecoveryR123.check(owner,generation);
    final stored=box.get(key),existing=stored is Map?_project(record,stored,privacy,owner):stored;
    if(record=='bank'&&!PrivateRecoveryR123.same(value,_project(record,value,privacy,owner)))throw StateError('Deleted recall schedule cannot be restored');
    if(existing is Map){
      try {if(jsonEncode(existing)==jsonEncode(value))return;} catch (_) { /* Preserve existing Hive write semantics. */ }
    }
    if(PrivateRecoveryR123.revisionSlots.containsKey(record)){
      final owner=AccountScope.id,generation=AccountScope.generation,previous=jsonEncode(stored);
      await PrivateRecoveryR123.recordPortableChange(owner,generation,record,existing is Map?existing:<String,dynamic>{},value);requireAccess(epoch);PrivateRecoveryR123.check(owner,generation);
      if(jsonEncode(box.get(key))!=previous)throw StateError('Revision evidence changed. Review again.');
      AcademicRevisionCacheR98.clear();
    }
    await box.put(key, value);await box.flush();
    requireAccess(epoch);
  });
  static Future<bool> restoreBrainSnapshot(String slot,Map expected,Map remote,Object? witnesses,int epoch,{required bool Function() guard})=>PrivateRecoveryR123.serial(()async{
    requireAccess(epoch);if(!{'brain_links','brain_interventions_r90'}.contains(slot))throw StateError('Unsupported deletion-aware slot');
    final owner=AccountScope.id,generation=AccountScope.generation,key=AccountScope.key('m02::$slot'),box=await _box();
    final privacy=await PrivateRecoveryR123.readPortable(owner,generation);requireAccess(epoch);PrivateRecoveryR123.check(owner,generation);
    final raw=box.get(key),local=raw is Map?_project(slot,raw,privacy,owner):<String,dynamic>{};
    if(!guard()||!PrivateRecoveryR123.same(local,expected))return false;
    final next=PrivateRecoveryR123.mergeSyncWitnesses(slot,privacy,witnesses);
    final projected=_project(slot,remote,next,owner);
    if(!PrivateRecoveryR123.same(remote,projected))throw StateError('Account copy includes a deleted record; review required');
    final metadata=await PrivateRecoveryR123.witness(owner,generation);requireAccess(epoch);PrivateRecoveryR123.check(owner,generation);
    if(metadata.containsKey(PrivateRecoveryR123.revisionKey(owner,slot))&&!PrivateRecoveryR123.same(local,projected))throw StateError('Legacy category deletion requires review');
    if(privacy.containsKey('clear_id')&&!PrivateRecoveryR123.same(local,projected))throw StateError('Local clear epoch differs; review required');
    final combined=PrivateRecoveryR123.changedPortable(slot,local,projected,next,owner:owner);
    if(!guard()||jsonEncode(box.get(key))!=jsonEncode(raw))return false;
    if(!PrivateRecoveryR123.same(privacy,combined))await PrivateRecoveryR123.writePortable(owner,generation,combined);
    requireAccess(epoch);PrivateRecoveryR123.check(owner,generation);if(!guard()||jsonEncode(box.get(key))!=jsonEncode(raw))return false;
    await box.put(key,projected);await box.flush();AcademicRevisionCacheR98.clear();requireAccess(epoch);return true;
  });

}
