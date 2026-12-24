import 'dart:math';
import 'package:hive_ce_flutter/hive_flutter.dart';
import 'account_scope.dart';
import 'auth_api.dart';
import 'academic_offline_pack_r99.dart';
import 'trust052.dart';

/// Connected operations are metered centrally. Offline packs are optional,
/// prepaid from the same Free allowance, device-local and expire at Lagos reset.
/// They are not financial, access, or institutional evidence.
class AcademicQuotaM24 {
  AcademicQuotaM24._();
  static final _random = Random.secure();
  static Future<void> _tail=Future<void>.value();
  static const offlineFeatures=<String,String>{
    'autopilot':'Academic Autopilot','ocr':'Document scans','study_advanced':'Advanced study',
    'topic_mastery':'Topic assessments','mock':'Mock exams','past_questions':'Past questions',
    'cgpa_simulator':'CGPA simulations','quick_study':'Quick Study','tomorrow_plan':'Tomorrow plans',
    'cv_export':'CV exports','revision_recommendations':'Revision recommendations',
    'regenerate_plan':'Plan regeneration','timetable_optimization':'Timetable optimization',
    'report_export':'Report exports','weak_topic_revision':'Weak-topic practice',
  };
  static String operation() {
    final b = List<int>.generate(16, (_) => _random.nextInt(256));
    b[6]=(b[6]&15)|64; b[8]=(b[8]&63)|128;
    final h=b.map((v)=>v.toRadixString(16).padLeft(2,'0')).join();
    return '${h.substring(0,8)}-${h.substring(8,12)}-${h.substring(12,16)}-${h.substring(16,20)}-${h.substring(20)}';
  }
  static int allowance(String feature, int fallback) {
    final raw=AuthApi.account?['subscription'];
    final quotas=raw is Map?raw['academic_quotas']:null;
    final limits=quotas is Map?quotas['limits']:null;
    final v=limits is Map?limits[feature]:null;
    return v is int && v>=0?v:fallback;
  }
  static const featureGates=<String,String>{
    'autopilot':'academic_coach','catch_up':'academic_coach','ocr':'smart_notes','study_advanced':'study',
    'topic_mastery':'academic_coach','mock':'academic_coach','past_questions':'questions','cgpa_simulator':'cgpa',
    'quick_study':'study','tomorrow_plan':'academic_coach','cv_export':'cv','revision_recommendations':'academic_coach',
    'regenerate_plan':'academic_coach','timetable_optimization':'timetable','report_export':'academic_report','weak_topic_revision':'academic_coach',
  };
  static void _featureCheck(String feature,int epoch) {
    _check(epoch);final gate=featureGates[feature];
    if(gate==null||!AuthApi.remoteFeatureEnabled(gate))throw StateError('Academic feature unavailable.');
  }
  static void _check(int epoch) {
    if(epoch!=AuthApi.sessionGeneration||!AuthApi.hasAcademicIntelligence)throw StateError('Academic access changed.');
  }
  static Future<T> _serial<T>(Future<T> Function() action) {
    final result=_tail.then((_)=>action());
    _tail=result.then<void>((_) {},onError:(Object _,StackTrace _){});
    return result;
  }
  static Future<Box<dynamic>> _box()=>Hive.openBox<dynamic>('campus_academic_offline_allowances_m24');
  static Future<int> reserved(String feature)async{
    final epoch=AuthApi.sessionGeneration;_check(epoch);
    final gate=featureGates[feature];if(gate==null||!AuthApi.remoteFeatureEnabled(gate)||!CampusTrust.enabled||!CampusTrust.requestProof)return 0;
    return AcademicOfflinePackR99.remaining(feature,_windowStart(feature),epoch);
  }
  static Future<int> _reconcileFeature(String feature,int epoch)async{
    final reports=await AcademicOfflinePackR99.reports(feature,epoch);_check(epoch);
    if(reports.isEmpty)return 0;
    final result=await AuthApi.reconcileAcademicOfflineR99(reports);_check(epoch);
    return AcademicOfflinePackR99.acknowledge(feature,reports,result,epoch);
  }
  static Future<int> reconcileOffline() {
    final epoch=AuthApi.sessionGeneration;
    return _serial(()async{
      _check(epoch);if(!CampusTrust.enabled||!CampusTrust.requestProof||!AuthApi.onlineAcademicTools)return 0;
      await AcademicOfflinePackR99.observePolicy(epoch);
      var conflicts=0;
      for(final feature in [...offlineFeatures.keys,'ai_core']){
        _check(epoch);if(!AuthApi.onlineAcademicTools)break;
        conflicts+=await _reconcileFeature(feature,epoch);
      }
      return conflicts;
    });
  }
  static int? _automaticEpoch;
  static final Stopwatch _automaticElapsed=Stopwatch();
  static bool _automaticRunning=false;
  /// Reconnect reports are bounded and dirty-only; no network poll is started
  /// from an offline/background session. Explicit refresh may retry immediately.
  static Future<void> reconcileOnReconnect({bool reconnected=false})async{
    final epoch=AuthApi.sessionGeneration;
    if(_automaticRunning||!AuthApi.onlineAcademicTools||!CampusTrust.enabled||!CampusTrust.requestProof)return;
    if(!reconnected&&_automaticEpoch==epoch&&_automaticElapsed.isRunning&&_automaticElapsed.elapsed<const Duration(minutes:5))return;
    _automaticRunning=true;_automaticEpoch=epoch;_automaticElapsed..reset()..start();
    try{await reconcileOffline();}finally{_automaticRunning=false;}
  }
  static Future<void> prepareOffline(String feature,{int amount=1}){
    final epoch=AuthApi.sessionGeneration;
    return _serial(()async{
      _featureCheck(feature,epoch);
      if(!offlineFeatures.containsKey(feature)||amount<1||amount>100)throw ArgumentError('Invalid offline pack');
      if(AuthApi.protectedStudyFeatures.contains(featureGates[feature])){await AuthApi.requireProtectedStudyAccess();_featureCheck(feature,epoch);}
      if(AuthApi.hasUnlimitedAcademicUsage)return;
      if(!CampusTrust.enabled||!CampusTrust.requestProof)throw StateError('A verified device is required for offline reservations.');
      await _reconcileFeature(feature,epoch);
      final box=await _box();_check(epoch);final key=AccountScope.key(feature);
      // Persist the reservation ID before calling the server; retry an ambiguous
      // request with the same ID, never charge a second time for a lost response.
      final pendingKey='$key::pending-r99';
      final prior=box.get(pendingKey);
      final status=await AuthApi.academicUsageStatus();_featureCheck(feature,epoch);await AcademicOfflinePackR99.observePolicy(epoch);
      final device=await CampusTrust.deviceId();_check(epoch);
      final featureStatus=(status['features'] as Map)[feature] as Map;
      final window=featureStatus['window_start'] as String;
      if(window!=_windowStart(feature))throw StateError('Device and server allowance windows differ. Check the device clock and reconnect.');
      final pending=prior is Map&&prior['window']==window&&(prior['device']==null||prior['device']==device)?Map<String,dynamic>.from(prior):{'id':operation(),'amount':amount,'window':window,'device':device};
      pending['device']=device;
      if(pending['amount']!=amount)throw StateError('Retry the previous reservation amount first.');
      final revision=status['revision'];if(revision is! int||revision<0)throw StateError('Current allowance policy unavailable.');
      await AcademicOfflinePackR99.checkCapacity(feature,window,pending['id'] as String,epoch,policyRevision:revision);
      await box.put(pendingKey,pending);_check(epoch);
      Map<String,dynamic> result;
      try {result=await AuthApi.recordAcademicUsage(feature,pending['id'] as String,amount,expectedWindow:window,offlineReservation:true);}
      on CampusAuthHttpException catch(e){if(e.status==409 || e.status==400 || e.status==403 || e.code=='free_quota_exhausted'){_check(epoch);await box.delete(pendingKey);}rethrow;}
      _check(epoch);
      if(result['limited']==false){await box.delete(pendingKey);return;}
      final grant=result['grant'];if(grant is! String)throw StateError('Server did not return a signed offline reservation.');
      _featureCheck(feature,epoch);await AcademicOfflinePackR99.observePolicy(epoch);
      await AcademicOfflinePackR99.add(feature,window,pending['id'] as String,amount,grant,epoch);_check(epoch);
      await box.delete(pendingKey);_check(epoch);
    });
  }
  static String coreWindow()=>AuthApi.academicTrustedNow.toUtc().add(const Duration(hours:1)).toIso8601String().substring(0,10);
  static Future<void> observeCorePolicy(Object? value) {
    final epoch=AuthApi.sessionGeneration;
    return _serial(()async{_check(epoch);if(!CampusTrust.enabled||!CampusTrust.requestProof)return;if(value is! int||value<0)throw StateError('Core policy unavailable.');await AcademicOfflinePackR99.observeCorePolicy(value,epoch);});
  }
  static Future<int> prepareCoreOffline({int amount=3}){
    final epoch=AuthApi.sessionGeneration;
    return _serial(()async{
      _check(epoch);
      if(amount<1||amount>5||!AuthApi.onlineAcademicTools||!AuthApi.remoteFeatureEnabled('academic_coach')||!CampusTrust.enabled||!CampusTrust.requestProof)throw StateError('Verified native access required for a prepaid chat pack.');
      await AuthApi.requireProtectedStudyAccess();_check(epoch);
      await _reconcileFeature('ai_core',epoch);_check(epoch);
      final status=await AuthApi.campusAiChatR161();_check(epoch);
      if(status['account']!=AccountScope.id||status['core_policy_revision'] is! int)throw StateError('Current core policy unavailable.');
      final policy=status['core_policy_revision'] as int;
      await AcademicOfflinePackR99.observeCorePolicy(policy,epoch);
      final box=await _box();_check(epoch);final window=coreWindow(),device=await CampusTrust.deviceId();_check(epoch);
      final pendingKey=AccountScope.key('ai_core::pending-r99'),prior=box.get(pendingKey);
      final pending=prior is Map&&prior['window']==window&&prior['device']==device?Map<String,dynamic>.from(prior):{'id':operation(),'amount':amount,'window':window,'device':device};
      if(pending['amount']!=amount)throw StateError('Retry the previous pack size first.');
      await AcademicOfflinePackR99.checkCapacity('ai_core',window,pending['id'] as String,epoch,policyRevision:policy);
      await box.put(pendingKey,pending);_check(epoch);
      final result=await AuthApi.campusAiChatR161(turn:{'action':'prepare_local','amount':amount,'expected_window':window},idempotencyKey:pending['id'] as String);_check(epoch);
      if(result['grant'] is! String||result['account']!=AccountScope.id||result['window']!=window||result['amount']!=amount||result['paid']!=AuthApi.currentPremiumAccess||result['policy_revision'] is! int)throw StateError('Invalid core pack receipt.');
      await AcademicOfflinePackR99.observeCorePolicy(result['policy_revision'] as int,epoch);
      await AcademicOfflinePackR99.add('ai_core',window,pending['id'] as String,amount,result['grant'] as String,epoch);_check(epoch);
      await box.delete(pendingKey);_check(epoch);
      return AcademicOfflinePackR99.remaining('ai_core',window,epoch);
    });
  }
  static Future<bool> spendCoreOffline(String id){
    final epoch=AuthApi.sessionGeneration;
    return _serial(()async{
      _check(epoch);if(!AuthApi.remoteFeatureEnabled('academic_coach')||AuthApi.protectedStudyBlocked||!CampusTrust.enabled||!CampusTrust.requestProof)return false;
      return AcademicOfflinePackR99.spend('ai_core',coreWindow(),id,1,epoch);
    });
  }
  static Future<DateTime> requireCoreOffline(String id){
    final epoch=AuthApi.sessionGeneration;
    return _serial(()async{
      _check(epoch);if(!AuthApi.remoteFeatureEnabled('academic_coach')||AuthApi.protectedStudyBlocked||!CampusTrust.enabled||!CampusTrust.requestProof)throw StateError('Offline authorization changed.');
      final expiry=await AcademicOfflinePackR99.requireSpent('ai_core',coreWindow(),id,1,epoch);_check(epoch);return expiry;
    });
  }
  static String _windowStart(String feature) {
    final lagos=AuthApi.academicTrustedNow.toUtc().add(const Duration(hours:1));
    var date=DateTime.utc(lagos.year,lagos.month,lagos.day);
    if({'past_questions','quick_study'}.contains(feature)){}
    else if({'cv_export','report_export'}.contains(feature)){date=DateTime.utc(lagos.year,lagos.month);}
    else {date=date.subtract(Duration(days:date.weekday-1));}
    return date.toIso8601String().substring(0,10);
  }
  static Future<void> use(String feature,{int amount=1,String? operationId}) {
    final epoch=AuthApi.sessionGeneration;final id=operationId??operation();
    return _serial(()async{
      _featureCheck(feature,epoch);
      if(amount<1||amount>100)throw ArgumentError('Invalid usage amount');
      if(AuthApi.protectedStudyFeatures.contains(featureGates[feature])){await AuthApi.requireProtectedStudyAccess();_featureCheck(feature,epoch);}
      if(AuthApi.hasUnlimitedAcademicUsage)return;
      if(offlineFeatures.containsKey(feature)){
        final box=await _box();_check(epoch);final key=AccountScope.key(feature);
        final window=_windowStart(feature);
        // Keep an ambiguous connected debit until the same operation is retried.
        // No private document or answer content is recorded in this journal.
        final retryKey='$key::online:${operationId??'next'}:$amount';
        final doneKey='$key::online-completed';
        final savedDone=box.get(doneKey);
        final done=savedDone is Map&&savedDone['window']==window&&savedDone['operations'] is Map?Map<String,int>.from(savedDone['operations'] as Map):<String,int>{};
        if(operationId!=null&&done.containsKey(id)){if(done[id]!=amount)throw StateError('Operation amount changed.');if(!AuthApi.onlineSessionVerified)throw StateError('Connect to confirm the original online operation.');return;}
        Future<void> completeOnline(Map<String,dynamic> result)async{
          _featureCheck(feature,epoch);
          if(operationId!=null&&result['limited']==true){
            done[id]=amount;
            await box.put(doneKey,{'window':window,'operations':done});
          }
          _check(epoch);await box.delete(retryKey);
        }
        final rawRetry=box.get(retryKey);
        final retry=rawRetry is Map&&rawRetry['window']==window?Map<String,dynamic>.from(rawRetry):null;
        if(retry!=null){
          try{final result=await AuthApi.recordAcademicUsage(feature,retry['id'] as String,amount,expectedWindow:window);await completeOnline(result);}
          on CampusAuthHttpException catch(e){if(e.status==409||e.status==400||e.status==403||e.code=='free_quota_exhausted'){_check(epoch);await box.delete(retryKey);}rethrow;}
          _check(epoch);return;
        }
        if(CampusTrust.enabled&&CampusTrust.requestProof){
          await AcademicOfflinePackR99.observePolicy(epoch);_featureCheck(feature,epoch);
          if(await AcademicOfflinePackR99.spend(feature,window,id,amount,epoch)){_featureCheck(feature,epoch);return;}
        }
        await box.put(retryKey,{'id':id,'window':window});_check(epoch);
        try{final result=await AuthApi.recordAcademicUsage(feature,id,amount,expectedWindow:window);await completeOnline(result);}
        on CampusAuthHttpException catch(e){if(e.status==409||e.status==400||e.status==403||e.code=='free_quota_exhausted'){_check(epoch);await box.delete(retryKey);}rethrow;}
        _check(epoch);return;
      }
      await AuthApi.recordAcademicUsage(feature,id,amount);_check(epoch);
    });
  }
}
