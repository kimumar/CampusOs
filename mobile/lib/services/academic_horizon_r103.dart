import 'dart:convert';
import 'academic_brain_r89.dart';
import 'academic_autopilot_m02.dart';
import 'academic_m02_storage.dart';
import 'auth_api.dart';
import 'lecture_storage.dart';
import 'study_mission_storage.dart';
import 'study_session_storage.dart';
import 'horizon_policy_r125.dart';
import 'academic_refresh_queue_r95.dart';
import 'package:flutter/widgets.dart';

/// Recompute an explicitly saved advisory outlook using its original capacity.
/// Free plans are never automatically regenerated or charged a quota unit.
/// Completion is authoritative in task/mission storage, never inferred here.
class AcademicHorizonR103 {
  static const record = 'brain_horizon_plan_r99';
  static bool permitted(int epoch) => epoch == AuthApi.sessionGeneration &&
      AuthApi.hasUnlimitedAcademicUsage && AuthApi.hasAcademicIntelligence &&
      AuthApi.remoteFeatureEnabled('academic_coach');
  static Map<String,int> remainingAvailability(DateTime now, int budget,
      Map<String,int> overrides, List<Map<String,dynamic>> missions,
      {List<Map<String,dynamic>> sessions=const []}) {
    final today=AcademicAutopilotM02.dayKey(now);
    final used=HorizonPolicyR125.usedToday(now,missions,sessions);
    return {...overrides,today:((overrides[today]??budget)-used).clamp(0,240).toInt()};
  }
  static Map<String,dynamic> build(DateTime now, Map<String,dynamic> settings,
      Map<String,int> overrides, {Map<String,dynamic> previous=const {}}) {
    final budget=settings['budget'] as int;
    final start=settings['start'] as int;
    final end=settings['end'] as int;
    final cs=settings['commitment_start'] as int?;
    final ce=settings['commitment_end'] as int?;
    if ((cs==null)!=(ce==null) || (cs!=null && (cs<0 || ce!>1440 || cs>=ce))) {
      throw ArgumentError('Invalid saved commitment');
    }
    final history=StudyMissionStorage.planningHistory(now);
    final remaining=remainingAvailability(now,budget,overrides,history,sessions:StudySessionStorage.all());
    return AcademicBrainR89.horizon(now:now,days:14,budget:budget,start:start,end:end,
      lectures:LectureStorage.getLectures().map((l)=>l.toMap()).toList(),
      commitments:[if(cs!=null)[cs,ce!]],overrides:remaining,
      candidates:(day)=>HorizonPolicyR125.candidates(day,now,
        StudyMissionStorage.suggestionsFor(day,advancedPlan:true,max:32,observedAt:now),history,previous).take(16).toList());
  }
  // One active pass and one trailing pass across home, coach and edit events.
  // Not a background service. UI revisions announce local writes or refresh status.
  static final changes=ValueNotifier<int>(0);
  static int? _pendingEpoch;
  static bool pending(int epoch)=>_pendingEpoch==epoch&&permitted(epoch);
  static void _setPending(int epoch,bool value){
    if(!permitted(epoch))return;
    final was=pending(epoch);_pendingEpoch=value?epoch:null;
    if(was!=value)changes.value++;
  }
  static void acknowledgeManualSave(int epoch)=>_setPending(epoch,false);
  static final _queue=AcademicRefreshQueueR95(permitted,(epoch,_) async {
    try{await refresh(epoch);}catch(_){_setPending(epoch,true);rethrow;}
  });
  static Future<void> request(int epoch)=>_queue.request(epoch,false);
  static bool get foreground {
    final state=WidgetsBinding.instance.lifecycleState;
    return state==null||state==AppLifecycleState.resumed;
  }
  static Future<bool> refresh(int epoch, {DateTime? at}) async {
    if(!permitted(epoch)||!foreground)return false;
    final previous=await AcademicM02Storage.read(record,epoch);
    final raw=previous['auto_settings'];
    if(raw is! Map || raw['enabled']!=true || !permitted(epoch)){_setPending(epoch,false);return false;}
    final settings=Map<String,dynamic>.from(raw);
    final overrides=await AcademicM02Storage.read('brain_horizon_settings_r91',epoch);
    if(!permitted(epoch)||!foreground)return false;
    var evaluated=false;
    final saved=await AcademicM02Storage.replaceIfCurrent(record,previous,{},epoch,
      guard:()=>permitted(epoch)&&foreground&&jsonEncode(AcademicM02Storage.cached('brain_horizon_settings_r91',epoch))==jsonEncode(overrides),
      compute:(){
        evaluated=true;
        final now=at??DateTime.now();
        final next=build(now,settings,AcademicBrainR89.currentOverrides(overrides['overrides'],now),previous:previous);
        // Timestamp alone must not force an unchanged write.
        if(jsonEncode(next['days'])==jsonEncode(previous['days'])&&next['capacity_minutes']==previous['capacity_minutes'])return null;
        next['auto_settings']=settings;
        next['generated_at']=previous['generated_at'];
        next['refreshed_at']=now.toUtc().toIso8601String();
        return next;
      });
    if(permitted(epoch)){
      _setPending(epoch,!evaluated);
      if(saved)changes.value++;
    }
    return saved;
  }
}
