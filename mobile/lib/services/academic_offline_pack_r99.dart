import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'account_scope.dart';
import 'auth_api.dart';
import 'trust052.dart';

/// The prepaid grant is signed by the server and bound to a registered device.
/// Counters live outside ordinary Hive/manual backup; never import counters from
/// another device. A modified/rooted client is not trusted as reward evidence.
class AcademicOfflinePackR99 {
  static const _store=FlutterSecureStorage();
  static String _key(String feature)=>'cw99_quota_${AccountScope.id}_$feature';
  static String _policyKey([String feature=''])=> feature=='ai_core'?'cw253_core_policy_${AccountScope.id}':'cw120_quota_policy_${AccountScope.id}';
  static Future<void> observeCorePolicy(int revision,int epoch)async{
    _check(epoch);if(revision<0)throw StateError('Invalid core policy.');
    final key=_policyKey('ai_core'),floor=int.tryParse(await _store.read(key:key)??'0')??0;_check(epoch);
    if(revision<floor)throw StateError('Core allowance policy moved backwards.');
    if(revision>floor){await _store.write(key:key,value:'$revision');_check(epoch);}
  }
  static Future<void> observePolicy(int epoch)async{
    _check(epoch);final revision=AuthApi.academicQuotaRevision;if(revision==null)return;
    final account=AccountScope.id;await CampusTrust.recordQuotaPolicy(account,revision);_check(epoch);
  }
  static Map<String,dynamic>? _payload(Object? certificate){
    if(certificate is! String||certificate.length>8192)return null;
    try{final parsed=jsonDecode(utf8.decode(CampusTrust.unb64(certificate.split('.').first)));return parsed is Map?Map<String,dynamic>.from(parsed):null;}catch(_){return null;}
  }
  static void _check(int epoch){if(epoch!=AuthApi.sessionGeneration||!AccountScope.active||!AuthApi.hasAcademicIntelligence)throw StateError('Academic access changed.');}
  static Future<Map<String,dynamic>> _read(String feature,String window,int epoch)async{
    _check(epoch);final key=_key(feature);final raw=await _store.read(key:key);_check(epoch);
    if(raw==null)return {'window':window,'grants':<Map<String,dynamic>>[],'spent':<String,int>{}};
    if(raw.length>1024*1024)throw StateError('Offline allowance storage requires review.');
    final parsed=jsonDecode(raw);
    if(parsed is! Map||parsed['window'] is! String)throw StateError('Invalid offline allowance storage.');
    if(parsed['window']!=window){if((parsed['window'] as String).compareTo(window)>0)throw StateError('Offline allowance clock moved backwards. Connect to verify your allowance.');return {'window':window,'grants':<Map<String,dynamic>>[],'spent':<String,int>{}};}
    if(parsed['grants'] is! List||parsed['spent'] is! Map||(parsed['grants'] as List).length>100||(parsed['spent'] as Map).length>10000)throw StateError('Invalid offline allowance storage.');
    return Map<String,dynamic>.from(parsed);
  }
  static Future<Map<String,dynamic>?> _verified(Map<String,dynamic> grant,String feature,String window,int epoch)async{
    _check(epoch);
    final token=grant['certificate'],id=grant['id'],units=grant['units'],remaining=grant['remaining'];
    if(grant['blocked']==true||token is! String||id is! String||units is! int||remaining is! int||units<1||units>100||remaining<0||remaining>units||!CampusTrust.enabled)return null;
    final account=AccountScope.id,device=await CampusTrust.deviceId();_check(epoch);
    final expiry=await CampusTrust.verify(token,account,requiredScope:'quota:$feature');_check(epoch);
    if(AccountScope.id!=account||await CampusTrust.deviceId()!=device)return null;_check(epoch);
    if(expiry==null||!expiry.isAfter(AuthApi.academicTrustedNow))return null;
    final payload=_payload(token);if(payload==null||!matchesIdentity(payload,account,device))return null;
    final scope=payload['scope'];final version=payload['entitlement_version'];
    final observedVersion=AuthApi.academicEntitlementVersion;
    if(version is! int||(observedVersion!=null&&version<observedVersion))return null;
    if(scope is! List)return null;
    final policy=scope.whereType<String>().where((v)=>v.startsWith('quota-policy:')).toList();
    if(policy.length!=1)return null; // Legacy pre-release certificates lack a policy binding.
    final revision=int.tryParse(policy.single.substring('quota-policy:'.length));
    if(revision==null||revision<0)return null;
    final floor=int.tryParse(await _store.read(key:_policyKey(feature))??'0')??0;_check(epoch);
    final observed=feature=='ai_core'?null:AuthApi.academicQuotaRevision;
    if(revision<floor||(observed!=null&&revision<observed))return null;
    final expected={'quota:$feature','quota-id:$id','quota-units:$units','quota-window:$window','quota-policy:$revision',if(feature=='ai_core')'quota-tier:${AuthApi.currentPremiumAccess?"plus":"free"}'};
    if(scope.length!=expected.length||!scope.every(expected.contains))return null;
    return {...grant,'expiry':expiry.toUtc().toIso8601String(),'verified_version':version,'verified_policy':revision};
  }
  static Future<List<Map<String,dynamic>>> _grants(Map<String,dynamic> pack,String feature,String window,int epoch)async{
    final out=<Map<String,dynamic>>[];final seen=<String>{};
    for(final raw in pack['grants'] as List){
      if(raw is! Map)throw StateError('Invalid offline allowance.');
      final item=await _verified(Map<String,dynamic>.from(raw),feature,window,epoch);
      if(item==null)continue;
      if(!seen.add(item['id'] as String))throw StateError('Duplicate offline grant.');out.add(item);
    }
    // A later verified grant may advance a floor while scanning. Do not
    // return earlier grants superseded during this same read.
    if(out.isEmpty)return out;
    final version=out.map((g)=>g['verified_version'] as int).reduce((a,b)=>a>b?a:b);
    final policy=out.map((g)=>g['verified_policy'] as int).reduce((a,b)=>a>b?a:b);
    final current=out.where((g)=>g['verified_version']==version&&g['verified_policy']==policy).toList();
    current.sort((a,b)=>(a['expiry'] as String).compareTo(b['expiry'] as String));return current;
  }
  static Future<void> _write(String feature,Map<String,dynamic> pack,int epoch)async{
    _check(epoch);final key=_key(feature);await _store.write(key:key,value:jsonEncode(pack));_check(epoch);
  }
  static Future<List<Map<String,dynamic>>> reports(String feature,int epoch)async{
    // Read the stored window even after expiry; expired prepaid units are not refunded.
    _check(epoch);final raw=await _store.read(key:_key(feature));_check(epoch);
    if(raw==null)return [];
    if(raw.length>1024*1024)throw StateError('Offline allowance storage requires review.');
    final parsed=jsonDecode(raw);if(parsed is! Map||parsed['window'] is! String||parsed['grants'] is! List||(parsed['grants'] as List).length>100)throw StateError('Invalid offline reports.');
    final out=<Map<String,dynamic>>[];final device=await CampusTrust.deviceId();_check(epoch);
    for(final g in parsed['grants'] as List){
      if(g is! Map||g['id'] is! String||g['units'] is! int||g['remaining'] is! int)throw StateError('Invalid grant.');
      final payload=_payload(g['certificate']);
      if(payload==null||payload['account']!=AccountScope.id||payload['device_key_id']!=device||g['blocked']==true)continue;
      final spent=(g['units'] as int)-(g['remaining'] as int);
      if(spent<0||spent>100)throw StateError('Invalid grant usage.');
      if(g['reported']==spent)continue;
      out.add({'feature':feature,'window':parsed['window'],'operation':g['id'],'spent':spent});
    }
    return out;
  }
  static Future<int> acknowledge(String feature,List<Map<String,dynamic>> reports,Map<String,dynamic> result,int epoch)async{
    _check(epoch);final states=result['states'];
    if(result['restored_units']!=0||states is! List||states.length!=reports.length)throw StateError('Invalid offline reconciliation receipt.');
    final byId=<String,Map>{};
    for(final state in states){
      if(state is! Map||state['operation'] is! String||state['blocked'] is! bool||byId.containsKey(state['operation']))throw StateError('Invalid offline reconciliation receipt.');
      byId[state['operation'] as String]=state;
    }
    if(reports.isEmpty)return 0;
    final window=reports.first['window'] as String;
    for(final report in reports){
      final state=byId[report['operation']];
      if(state==null||state['feature']!=feature||state['window']!=window||report['window']!=window|| (state['blocked']!=true&&state['spent']!=report['spent']))throw StateError('Invalid offline reconciliation receipt.');
    }
    final pack=await _read(feature,window,epoch);final next=<Map<String,dynamic>>[];
    for(final raw in pack['grants'] as List){
      final g=Map<String,dynamic>.from(raw as Map);final state=byId[g['id']];
      if(state!=null){if(state['blocked']==true){g['blocked']=true;}else{g['reported']=state['spent'];}}
      next.add(g);
    }
    await _write(feature,{...pack,'grants':next},epoch);
    return byId.values.where((state)=>state['blocked']==true).length;
  }
  static Future<int> remaining(String feature,String window,int epoch)async{
    final pack=await _read(feature,window,epoch);final rows=await _grants(pack,feature,window,epoch);
    return rows.fold<int>(0,(sum,g)=>sum+(g['remaining'] as int));
  }
  static Future<void> checkCapacity(String feature,String window,String id,int epoch,{required int policyRevision})async{
    _check(epoch);final floor=int.tryParse(await _store.read(key:_policyKey(feature))??'0')??0;_check(epoch);
    if(policyRevision<floor||(feature!='ai_core'&&(AuthApi.academicQuotaRevision??0)>policyRevision))throw StateError('The allowance policy history needs verification before reserving units.');
    final pack=await _read(feature,window,epoch);final device=await CampusTrust.deviceId();_check(epoch);
    final rows=(pack['grants'] as List).where((g)=>g is Map&&_payload(g['certificate'])?['device_key_id']==device).toList();
    if(rows.length>=100&&!rows.any((g)=>g['id']==id))throw StateError('Offline reservation storage is full for this window. Use the online allowance or wait for reset.');
  }
  static Future<void> add(String feature,String window,String id,int units,String token,int epoch)async{
    final pack=await _read(feature,window,epoch);final device=await CampusTrust.deviceId();_check(epoch);
    final raw=(pack['grants'] as List).where((g)=>g is Map&&_payload(g['certificate'])?['device_key_id']==device).toList();
    // Keep credited grant IDs even when spent/expired for this window. A lost
    // acknowledgement may not recreate the local unit balance.
    final previous=raw.where((g)=>g is Map&&g['id']==id).toList();
    if(previous.isNotEmpty){if(previous.length!=1||previous.single['certificate']!=token||await _verified(Map<String,dynamic>.from(previous.single as Map),feature,window,epoch)==null)throw StateError('Existing offline reservation needs review.');return;}
    if(raw.length>=100)throw StateError('Offline grant limit reached for this window.');
    final grant=await _verified({'id':id,'units':units,'remaining':units,'certificate':token},feature,window,epoch);
    if(grant==null)throw StateError('Invalid or expired offline allowance certificate.');
    await _write(feature,{...pack,'grants':[...raw,grant]},epoch);
  }
  // These checks run only after signature validation by _grants. They never
  // confer authority by themselves or accept an unsigned certificate.
  static bool matchesIdentity(Map payload,String account,String device)=>payload['account']==account&&payload['device_key_id']==device;
  static bool replayAllowed(Map spent,Map evidence,String operation,int amount,Iterable<String> valid){
    final ids=evidence[operation],allowed=valid.toSet();
    return spent[operation]==amount&&ids is List&&ids.isNotEmpty&&ids.every((id)=>id is String&&allowed.contains(id))&&ids.toSet().length==ids.length;
  }
  static Future<DateTime> requireSpent(String feature,String window,String operation,int amount,int epoch)async{
    final pack=await _read(feature,window,epoch);
    final active=await _grants(pack,feature,window,epoch);_check(epoch);
    final valid=active.where((g)=>DateTime.parse(g['expiry'] as String).isAfter(AuthApi.academicTrustedNow)).map((g)=>g['id'] as String);
    final evidence=pack['spent_grants'];
    if(evidence is! Map||!replayAllowed(pack['spent'] as Map,evidence,operation,amount,valid))throw StateError('Offline authorization expired or changed.');
    final ids=(evidence[operation] as List).toSet();
    final expiry=active.where((g)=>ids.contains(g['id'])).map((g)=>DateTime.parse(g['expiry'] as String)).reduce((a,b)=>a.isBefore(b)?a:b);
    _check(epoch);return expiry;
  }
  static Future<bool> spend(String feature,String window,String operation,int amount,int epoch)async{
    if(amount<1||amount>100)throw ArgumentError('Invalid usage amount');
    final pack=await _read(feature,window,epoch);final spent=Map<String,int>.from(pack['spent'] as Map);
    final evidence=pack['spent_grants'] is Map?Map<String,dynamic>.from(pack['spent_grants'] as Map):<String,dynamic>{};
    final now=AuthApi.academicTrustedNow;
    final active=(await _grants(pack,feature,window,epoch)).where((g)=>DateTime.parse(g['expiry'] as String).isAfter(AuthApi.academicTrustedNow)&&DateTime.parse(g['expiry'] as String).isAfter(now)).toList();
    if(spent.containsKey(operation)){
      if(spent[operation]!=amount)throw StateError('Operation amount changed.');
      final valid=active.map((g)=>g['id'] as String);
      if(!replayAllowed(spent,evidence,operation,amount,valid))throw StateError('The original offline authorization expired or changed. Start a new operation.');
      return true;
    }
    if(active.fold<int>(0,(sum,g)=>sum+(g['remaining'] as int))<amount)return false;
    if(spent.length>=10000)throw StateError('Offline operation history limit reached.');
    var left=amount;final changed=<String,Map<String,dynamic>>{};
    for(final g in active){if(left==0)break;final remaining=g['remaining'] as int;final take=remaining<left?remaining:left;if(take>0)changed[g['id'] as String]={...g,'remaining':remaining-take};left-=take;}
    spent[operation]=amount;evidence[operation]=changed.keys.toList();
    await _write(feature,{...pack,'grants':[for(final g in pack['grants'] as List) changed[g['id']]??g],'spent':spent,'spent_grants':evidence},epoch);return true;
  }
}
