import 'academic_task_storage.dart';
import 'academic_m02_rules.dart';
import 'academic_m02_storage.dart';
import 'auth_api.dart';
import 'study_session_storage.dart';

/// App-wide foreground recovery. No background OS execution, uploads of local
/// records, or access beyond the currently verified account.
class AcademicRecoveryM08 {
  static bool _running=false;
  static int editors=0;
  static Future<bool> tick() async {
    if(_running || editors>0 || !AuthApi.remoteFeatureEnabled('exam_rescue') || !AuthApi.onlineSessionVerified || !AuthApi.hasAcademicIntelligence)return false;
    _running=true;final epoch=AuthApi.sessionGeneration;
    try {
      final state=await AcademicM02Storage.read('exam',epoch);
      final now=DateTime.now();final day=AcademicM02Rules.day(now);
      final budget=state['daily_minutes'];final raw=state['plan'];
      if(state['auto_replan']!=true || state['auto_attempt_day']==day || budget is! int || budget<15 || budget>180 || raw is! Map)return false;
      final plan=Map<String,dynamic>.from(raw);final key=state['plan_key']?.toString()??'';
      await StudySessionStorage.initialize();AcademicM02Storage.requireAccess(epoch);
      final sessions=StudySessionStorage.all();final manual=(state['done'] is List ? state['done'] as List : []).map((v)=>v.toString()).toSet();
      final done={...manual,...AcademicM02Rules.timedRescueBlocks(plan,key,sessions,now)};
      if(!AcademicM02Rules.missedBlocks(plan,done,now))return false;
      final all=AcademicM02Rules.remainingTopics(plan,done,timedMinutes:AcademicM02Rules.timedRescueMinutes(plan,key,sessions,now));
      // Expired plans need deliberate student review; do not erase unfinished expired exams.
      if(all.isEmpty || all.any((t)=> '${t['exam_date']}'.compareTo(day)<=0) || editors>0)return false;
      await AcademicTaskStorage.initialize();AcademicM02Storage.requireAccess(epoch);
      if(!AcademicM02Rules.rescueCurrent(all,AcademicTaskStorage.all(includeDone:false),state['exam_bindings'],now))return false;
      final reservation={...state,'auto_attempt_day':day};
      if(!await AcademicM02Storage.replaceIfCurrent('exam',state,reservation,epoch))return false;
      if(editors>0 || !AuthApi.remoteFeatureEnabled('exam_rescue') || !AuthApi.onlineSessionVerified)return false;
      final result=await AuthApi.examRescueM02(all,budget,catchUp:true,availability:AcademicM02Rules.rescueAvailability(state['availability']));
      if(result['scheduled_minutes']==0)return false;
      AcademicM02Storage.requireAccess(epoch);
      if(editors>0 || !AuthApi.remoteFeatureEnabled('exam_rescue') || !AuthApi.onlineSessionVerified)return false;
      if(!AcademicM02Rules.rescueCurrent(all,AcademicTaskStorage.all(includeDone:false),state['exam_bindings'],DateTime.now()))return false;
      final old=AcademicM02Rules.maps(plan['topics']).fold<int>(0,(n,t)=>n+(t['estimated_minutes'] as int));
      final remaining=all.fold<int>(0,(n,t)=>n+(t['estimated_minutes'] as int));
      return await AcademicM02Storage.replaceIfCurrent('exam',reservation,{...reservation,'plan':result,'plan_key':DateTime.now().toUtc().microsecondsSinceEpoch.toString(),'done':<String>[],'prior_completed_minutes':(state['prior_completed_minutes'] as int? ?? 0)+old-remaining},epoch);
    } catch (_) {return false;} finally {_running=false;}
  }
}
