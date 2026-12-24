import 'dart:math' as math;
import 'dart:convert';
import 'academic_autopilot_m02.dart';
import 'academic_numeric_r211.dart';
import 'activity_forecast_r101.dart';
import 'revision_m02.dart';
import 'academic_retention_r99.dart';
import 'academic_revision_cache_r98.dart';

/// Local, explainable course coaching. No grades, probabilities of passing,
/// institutional assessments or automatic completion are inferred.
class AcademicInsightsR88 {
  static String text(Object? x) => x?.toString().trim() ?? '';
  static DateTime? observed(Object? value, DateTime now, DateTime cutoff) {
    final at=DateTime.tryParse(text(value));
    return at==null||at.isAfter(now)||at.isBefore(cutoff)?null:at;
  }
  static Object? _canonical(Object? value){
    if(value is Map){final keys=value.keys.map((k)=>k.toString()).toList()..sort();return {for(final k in keys)k:_canonical(value[k])};}
    if(value is List)return value.map(_canonical).toList();
    return value is String||value is num||value is bool||value==null?value:value.toString();
  }
  /// Conflicting duplicates are excluded rather than arbitrarily counted.
  static List<Map<String,dynamic>> distinct(List<Map<String,dynamic>> rows,String field,DateTime now,DateTime cutoff,{bool strictIdentity=false}) {
    final eligibility=[for(final row in rows) observed(row[field],now,cutoff)!=null];
    // Cache only selected indices. Return current source rows, not cached
    // private record copies; all conflicting duplicate fields stay in the key.
    final indices=AcademicRevisionCacheR98.memo<List<int>>('distinct-r122',[field,rows,eligibility,strictIdentity],(){
      final byId=<String,int>{},conflicted=<String>{};
      for(var i=0;i<rows.length;i++){
        final row=rows[i],id=text(rows[i]['id']);
        if(id.isEmpty||!eligibility[i])continue;
        final old=byId[id];
        if(old!=null&&jsonEncode(_canonical(rows[old]))!=jsonEncode(_canonical(row))){conflicted.add(id);continue;}
        byId[id]=i;
      }
      if(strictIdentity){
        for(final row in rows){final id=text(row['id']);final old=byId[id];if(old!=null&&!identical(rows[old],row)&&jsonEncode(_canonical(rows[old]))!=jsonEncode(_canonical(row)))conflicted.add(id);}
      }
      return byId.entries.where((e)=>!conflicted.contains(e.key)).map((e)=>e.value).toList();
    },(v)=>List<int>.of(v));
    return [for(final index in indices) rows[index]];
  }
  static List<Map<String,dynamic>> timed(List<Map<String,dynamic>> sessions,DateTime now,DateTime cutoff) => distinct(sessions,'finished_at',now,cutoff,strictIdentity:true).where((r){
    final m=r['timed_minutes'];return r['deleted']!=true&&r['is_deleted']!=true&&r['is_deleted']!=1&&r['archived']!=true&&m is int&&m>=0&&m<=1440;
  }).toList();
  /// Read-only weekly evidence. No grade, mastery claim, generated-answer or award is inferred.
  static Map<String,dynamic> weeklyEvidence({required List<Map<String,dynamic>> sessions,required List<Map<String,dynamic>> recall,required List<Map<String,dynamic>> attempts,required List<Map<String,dynamic>> tasks,required Set<String> active,required DateTime now,required int? historyDays,bool scoped=false}) {
    final days=historyDays==null?7:historyDays.clamp(0,7).toInt();
    final local=now.toLocal(),cutoff=DateTime(local.year,local.month,local.day-days+1);
    bool live(Map r)=>r['deleted']!=true&&r['is_deleted']!=true&&r['is_deleted']!=1&&r['archived']!=true;
    bool known(Map r)=>active.contains(text(r['course_id']))||(!scoped&&text(r['course_id']).isEmpty);
    final work=days==0?<Map<String,dynamic>>[]:timed(sessions,now,cutoff).where((r)=>known(r)&&(r['timed_minutes'] as int)>0).toList();
    final ratings=days==0?<Map<String,dynamic>>[]:distinct(recall,'created_at',now,cutoff,strictIdentity:true).where((r)=>live(r)&&known(r)&&{'Again','Hard','Good','Easy'}.contains(r['rating'])).toList();
    final scores=days==0?<Map<String,dynamic>>[]:AcademicRetentionR99.observations(attempts,now,cutoff:cutoff).where(known).toList();
    final completed=days==0?<Map<String,dynamic>>[]:distinct(tasks,'completed_at',now,cutoff,strictIdentity:true).where((r)=>live(r)&&known(r)&&r['done']==true).toList();
    final activity={for(final r in work)AcademicAutopilotM02.dayKey(DateTime.parse(text(r['finished_at'])).toLocal())};
    var streak=0;var cursor=local;
    if(!activity.contains(AcademicAutopilotM02.dayKey(cursor)))cursor=DateTime(local.year,local.month,local.day-1);
    for(var i=0;i<days&&activity.contains(AcademicAutopilotM02.dayKey(cursor));i++){streak++;cursor=DateTime(cursor.year,cursor.month,cursor.day-1);}
    final correct=scores.where((r)=>r['correct']==true).length;
    final achievements=<String>[if(activity.length>=3)'Recorded timed study on 3 days',if(activity.length==7)'Recorded timed study on all 7 days',if(scores.map((r)=>AcademicRetentionR99.identity(r)).toSet().length>=5)'Attempted 5 distinct scored practice questions'];
    return {'window_days':days,'sessions':work.length,'minutes':minutes(work),'recalls':ratings.length,'scored':scores.length,'correct':correct,'completed_tasks':completed.length,'active_days':activity.length,'streak':streak,'achievements':achievements,'official_grades_available':false};
  }
  static String weeklyEvidenceText(Map<String,dynamic> r)=>'Recorded local evidence · ${r['window_days']} calendar days: ${r['sessions']} timed sessions, ${r['minutes']} minutes, ${r['recalls']} self-rated recall records, ${r['correct']}/${r['scored']} scored practice answers, ${r['completed_tasks']} tasks marked complete. Timed-study streak: ${r['streak']} days. ${r['scored']==0?'No scored practice evidence; accuracy unknown.':'Practice results are not official grades.'} Missing records do not establish lack of study. Generated explanations and hypothetical CGPA scenarios are not grades or earned achievements.';
  static int minutes(List<Map<String,dynamic>> sessions) {
    final totals=<String,int>{};
    for(final r in sessions){
      final at=DateTime.tryParse(text(r['finished_at']));final m=r['timed_minutes'];
      if(at==null||m is! int||m<0||m>1440)continue;
      final key=AcademicAutopilotM02.dayKey(at.toLocal());
      totals[key]=math.min(1440,(totals[key]??0)+m);
    }
    return totals.values.fold(0,(a,b)=>a+b);
  }
  static List<Map<String,dynamic>> topicEvidence(List<Map<String,dynamic>> recall,List<Map<String,dynamic>> attempts,Map<String,dynamic> bank,DateTime now,{required int? historyDays}){
    final cutoff=historyDays==null?DateTime.utc(1970):now.subtract(Duration(days:historyDays.clamp(1,3650).toInt()));
    bool reviewed(Object? raw){final at=DateTime.tryParse(text(raw));return at!=null&&!at.isAfter(now);}
    final timeState=<bool>[
      for(final r in recall) ...[observed(r['created_at'],now,cutoff)!=null,reviewed(r['reviewed_at']),
        if(bank[text(r['id'])] is Map) reviewed((bank[text(r['id'])] as Map)['reviewed_at'])],
      for(final a in attempts) observed(a['created_at'],now,cutoff)!=null,
    ];
    return AcademicRevisionCacheR98.memo('topic-evidence-r114',[recall,attempts,bank,historyDays,timeState,now.timeZoneOffset.inSeconds],
      ()=>_topicEvidence(recall,attempts,bank,now,cutoff),AcademicRevisionCacheR98.cloneRows);
  }
  static List<Map<String,dynamic>> _topicEvidence(List<Map<String,dynamic>> recall,List<Map<String,dynamic>> attempts,Map<String,dynamic> bank,DateTime now,DateTime cutoff){
    final effective=distinct(recall,'created_at',now,cutoff).map((r)=>RevisionM02.effectiveRecall(r,bank,now)).toList();
    return AcademicAutopilotM02.mastery(effective,distinct(attempts,'created_at',now,cutoff),now,historyDays:null);
  }
  static List<Map<String,dynamic>> courses({required List<Map<String,dynamic>> courses,required List<Map<String,dynamic>> tasks,required List<Map<String,dynamic>> sessions,required List<Map<String,dynamic>> recall,required List<Map<String,dynamic>> attempts,required Map<String,dynamic> bank,required DateTime now,required int? historyDays})=>AcademicRevisionCacheR98.memo('courses-r119',[courses,tasks,sessions,recall,attempts,bank,now,historyDays],()=>_courses(courses:courses,tasks:tasks,sessions:sessions,recall:recall,attempts:attempts,bank:bank,now:now,historyDays:historyDays),AcademicRevisionCacheR98.cloneRows);
  static List<Map<String,dynamic>> _courses({required List<Map<String,dynamic>> courses,required List<Map<String,dynamic>> tasks,required List<Map<String,dynamic>> sessions,required List<Map<String,dynamic>> recall,required List<Map<String,dynamic>> attempts,required Map<String,dynamic> bank,required DateTime now,required int? historyDays}) {
    final cutoff=historyDays==null?DateTime.utc(1970):now.subtract(Duration(days:historyDays.clamp(1,3650).toInt()));
    final scopedRecall=distinct(recall,'created_at',now,cutoff);
    final scopedAttempts=distinct(attempts,'created_at',now,cutoff,strictIdentity:true).where((a)=>a['deleted']!=true&&a['is_deleted']!=true&&a['is_deleted']!=1&&a['archived']!=true).toList();
    final scopedSessions=timed(sessions,now,cutoff);
    final mastery=topicEvidence(scopedRecall,scopedAttempts,bank,now,historyDays:null);
    final reviews=RevisionM02.dueItems(scopedRecall,scopedAttempts,bank,now,includeMaintenance:true);
    final recent=now.subtract(const Duration(days:7));
    final previous=now.subtract(const Duration(days:14));
    // Build course-local partitions once rather than scan every history for each course.
    Map<String,List<Map<String,dynamic>>> partition(List<Map<String,dynamic>> rows){
      final out=<String,List<Map<String,dynamic>>>{};
      for(final row in rows){(out[text(row['course_id'])]??=[]).add(row);}
      return out;
    }
    final taskByCourse=partition(tasks),topicByCourse=partition(mastery),reviewByCourse=partition(reviews),studyByCourse=partition(scopedSessions);
    final retentionByCourse=partition(AcademicRetentionR99.observations(attempts,now,cutoff:cutoff));
    final result=<Map<String,dynamic>>[];
    final seen=<String>{};
    for(final c in courses){
      final id=text(c['id']);if(id.isEmpty||c['is_deleted']==true||!seen.add(id))continue;
      final courseTasks=(taskByCourse[id]??[]).where((r)=>r['done']!=true&&r['archived']!=true&&r['deleted']!=true).toList();
      final urgent=<Map<String,dynamic>>[];var overdue=0;DateTime? nearest;
      final taskIds=<String>{};
      for(final t in courseTasks){
        final key=text(t['id']);final due=DateTime.tryParse(text(t['due_at']));
        if(key.isEmpty||due==null||!taskIds.add(key))continue;
        final exam={'exam','test'}.contains(t['kind']);
        if(due.isBefore(now)){if(!exam)overdue++;continue;}
        if(nearest==null||due.isBefore(nearest))nearest=due;
        if(!due.isAfter(now.add(const Duration(days:3))))urgent.add(t);
      }
      final topics=topicByCourse[id]??<Map<String,dynamic>>[];
      final due=reviewByCourse[id]??<Map<String,dynamic>>[];
      final weak=topics.where((r)=>r['needs_review']==true).toList();
      final difficultDue=due.where((r)=>r['difficult']==true).length;
      final study=studyByCourse[id]??<Map<String,dynamic>>[];
      final currentMinutes=minutes(study.where((r)=>observed(r['finished_at'],now,recent)!=null).toList());
      final priorMinutes=minutes(study.where((r){final at=observed(r['finished_at'],now,previous);return at!=null&&at.isBefore(recent);}).toList());
      final distinctScored=topics.fold<int>(0,(n,r)=>n+(r['unique_questions'] as int? ??0));
      final forecast=AcademicAutopilotM02.studyForecast(study,now,historyDays:historyDays);
      final retention=AcademicRetentionR99.fitObservations(retentionByCourse[id]??[]);
      final retentionNote=retention['validated']==true?'Personalized repeat-question review timing: ${retention['repeat_observations']} repeat observations; ${retention['held_out']} held-out scores, Brier error ${(retention['brier'] as double).toStringAsFixed(2)} vs baseline ${(retention['baseline_brier'] as double).toStringAsFixed(2)}. Recorded repeat correctness only.':'Standard review timing: ${retention['repeat_observations']} repeat observations; insufficient validated delay evidence. Not a mastery estimate.';
      final reasons=<String>[];var priority=0;
      if(overdue>0){reasons.add('$overdue overdue assignment(s)');priority=95;}
      if(urgent.isNotEmpty){reasons.add('${urgent.length} deadline(s) within 72 hours');priority=math.max(priority,90);}
      if(difficultDue>0){reasons.add('$difficultDue difficult review item(s) due');priority=math.max(priority,84);}
      if(weak.isNotEmpty){reasons.add('${weak.length} topic(s) with recorded unresolved difficulty');priority=math.max(priority,76);}
      if(due.isNotEmpty&&difficultDue==0){reasons.add('${due.length} maintenance review(s) due');priority=math.max(priority,65);}
      if(priorMinutes>0&&currentMinutes*2<priorMinutes){reasons.add('Recorded study time fell compared with the preceding week');priority=math.max(priority,55);}
      if(topics.isEmpty&&currentMinutes==0){reasons.add('No recent learning evidence for this course');priority=math.max(priority,35);}
      final action=overdue>0||urgent.isNotEmpty?'Plan the nearest recorded deadline':difficultDue>0||weak.isNotEmpty?'Practise weak topics and review mistakes':due.isNotEmpty?'Complete scheduled retrieval practice':topics.isEmpty?'Record a short study or recall session':currentMinutes*2<priorMinutes?'Resume with a manageable study block':'Continue spaced practice';
      result.add({'course_id':id,'course_code':text(c['code']),'course_name':text(c['title']),'priority':priority,'status':priority>=90?'Deadline attention':priority>=65?'Revision attention':topics.isEmpty?'Evidence limited':priority>=55?'Routine attention':'Maintain routine','reasons':reasons,'next_action':action,'nearest_deadline':nearest?.toIso8601String(),'weekly_minutes':currentMinutes,'prior_week_minutes':priorMinutes,'pace_minutes':forecast?['recent_weighted_minutes'],'pace_observed_days':forecast?['observed_days'],'validated_activity':forecast?['forecast_minutes'],'activity_low':forecast?['empirical_low'],'activity_high':forecast?['empirical_high'],'activity_drift':forecast?['drift']==1,'activity_error':forecast?['holdout_mae'],'activity_forecast_status':forecast?['forecast_status'],'activity_forecast_explanation':ActivityForecastR101.explanation(forecast),'retention_explanation':retentionNote,'retention_validated':retention['validated'],'weak_topics':weak.length,'due_items':due.length,'unique_questions':distinctScored,'evidence_note':distinctScored>=5?'Multiple distinct practice questions':distinctScored>0?'Limited scored practice':'No scored practice evidence'});
    }
    result.sort((a,b){final p=(b['priority'] as int).compareTo(a['priority'] as int);return p!=0?p:text(a['course_id']).compareTo(text(b['course_id']));});
    return result;
  }
  /// Compare the latest observation of the same question in each seven-day window.
  /// Local correctness only; no inference about official grades or question difficulty.
  /// Classify the recorded selected option only when an independent exact
  /// scalar/units computation agrees with the stored correct option. No
  /// working is recorded by this practice schema, so never assert a cause.
  static String? recordedDiscrepancy(Map raw){
    final q=raw['question'],o=raw['options'],ci=raw['correct_index'],chosen=raw['chosen_index'];
    if(raw['correct']!=false||q is! String||q.length>180||o is! List||o.length!=4||ci is! int||ci<0||ci>3||chosen is! int||chosen<0||chosen>3||chosen==ci||o.any((x)=>x is! String))return null;
    final formula=RegExp(r'^select the expression equivalent to (.{1,150})$',caseSensitive:false).firstMatch(q.trim());
    if(formula!=null){String? coeff(String t){final r=AcademicNumericR211.answer('simplify $t',strict:true);return r?['status']=='ok'&&r?['kind']=='polynomial'?jsonEncode(r!['values']):null;}final expected=coeff(formula[1]!),all=o.map((x)=>coeff(x as String)).toList();return expected!=null&&all.every((x)=>x!=null)&&all.where((x)=>x==expected).length==1&&all[ci]==expected&&all[chosen]!=expected?'formula_option':null;}
    final calc=AcademicNumericR211.answer(q,strict:true);if(calc==null||calc['status']!='ok'||calc['value'] is! num||calc['kind']!=null||calc['advanced']==true||calc['verification']==true)return null;
    final expected=(calc['value'] as num).toDouble(),unit=calc['unit']??'';
    final pattern=RegExp(r'^([+-]?(?:\d+(?:\.\d+)?|\.\d+))(?:\s+([A-Za-z][A-Za-z0-9*/^\-]{0,24}))?$');
    final a=pattern.firstMatch((o[ci] as String).trim()),b=pattern.firstMatch((o[chosen] as String).trim());if(a==null||b==null||(a[2]??'')!=unit)return null;
    final av=double.tryParse(a[1]!),bv=double.tryParse(b[1]!);if(av==null||bv==null||!av.isFinite||!bv.isFinite||!expected.isFinite||av!=expected)return null;
    if(unit!='')return (b[2]??'')!=unit?'unit_option':bv!=expected?'conversion_value':null;
    final explicit=RegExp(r'^(?:calculate|compute|evaluate) (.+?) where (.+)$',caseSensitive:false).firstMatch(q),work=raw['worked_expression'];
    if(explicit!=null&&work is String&&work.length<=180&&RegExp(r'^[a-zA-Z0-9_().+*/^% -]+$').hasMatch(work)&&(b[2]??'')==''&&bv!=expected){final check=AcademicNumericR211.answer('calculate $work where ${explicit[2]}',strict:true);if(check?['status']=='ok'&&check?['kind']==null&&check?['advanced']!=true&&check?['unit']==null&&check?['value'] is num){if(check!['value']==bv&&bv!=expected)return 'recorded_expression';if(check['value']==expected)return 'recorded_evaluation';}}
    // No causal inference from a student's optional working.
    return (b[2]??'')==''&&bv!=expected&&RegExp(r'^(?:(?:calculate|compute|evaluate|what is)\s+)?[0-9()+*/.\-\s]+\??$',caseSensitive:false).hasMatch(q.trim())?'arithmetic_value':null;
  }
  static Map<String,Map<String,int>> recoveryComparisons(List<Map<String,dynamic>> attempts,Set<String> courseIds,DateTime now,int? days,{bool includeDiagnosis=false,int windowDays=7,bool requireQuestionContent=false}){
    if(windowDays<1||windowDays>7||days!=null&&days<2*windowDays)return {};
    final split=now.subtract(Duration(days:windowDays)),cutoff=now.subtract(Duration(days:2*windowDays));
    final earlier=<String,({String course,DateTime at,bool correct,String signature,String? discrepancy})>{},recent=<String,({String course,DateTime at,bool correct,String signature,String? discrepancy})>{};
    final conflicts=<String>{},signatures=<String,String>{};
    for(final a in distinct(attempts,'created_at',now,cutoff,strictIdentity:true)){
      if(a['deleted']==true||a['is_deleted']==true||a['is_deleted']==1||a['archived']==true)continue;
      final at=DateTime.parse(text(a['created_at']));final results=a['results'];if(results is! List||results.isEmpty||results.length>40||results.whereType<Map>().length!=results.length)continue;
      final questionIds=results.map((r)=>r['question_id']).toSet();if(questionIds.length!=results.length||a['total']!=results.length||a['correct']!=results.where((r)=>r['correct']==true).length)continue;
      for(final raw in results.whereType<Map>()){
        final c=text(raw['course_id']),q=text(raw['question_id']),topic=text(raw['topic']);final correct=raw['correct'];
        if(!courseIds.contains(c)||q.isEmpty||topic.isEmpty||correct is! bool||raw['deleted']==true||raw['archived']==true||raw['is_deleted']==true||raw['is_deleted']==1||raw['review_required']==true)continue;
        if(!q.startsWith('institutional:')||raw.containsKey('options')){final o=raw['options'],ci=raw['correct_index'],chosen=raw['chosen_index'];if(o is! List||o.length!=4||o.any((x)=>x is! String)||ci is! int||ci<0||ci>3||chosen!=null&&(chosen is! int||chosen<0||chosen>3)||correct!=(chosen==ci))continue;}
        if(requireQuestionContent&&(raw['question'] is! String||text(raw['question']).isEmpty||raw['options'] is! List))continue;final k=jsonEncode([c,q,topic]);final signature=jsonEncode([raw['correct_index'],raw['question'],raw['options']]);
        if(signatures.containsKey(k)&&signatures[k]!=signature)conflicts.add(k);signatures[k]=signature;final target=at.isBefore(split)?earlier:recent;final old=target[k];final discrepancy=includeDiagnosis?recordedDiscrepancy(raw):null;
        if(old!=null&&old.at==at&&(old.correct!=correct||old.signature!=signature||old.discrepancy!=discrepancy)){conflicts.add(k);continue;}
        if(old==null||at.isAfter(old.at))target[k]=(course:c,at:at,correct:correct,signature:signature,discrepancy:discrepancy);
      }
    }
    final result=<String,Map<String,int>>{};
    for(final entry in earlier.entries){final b=recent[entry.key],a=entry.value;if(b==null||conflicts.contains(entry.key)||a.signature!=b.signature)continue;
      final row=result.putIfAbsent(a.course,()=>{'pairs':0,'earlier_correct':0,'recent_correct':0});row['pairs']=row['pairs']!+1;if(a.correct)row['earlier_correct']=row['earlier_correct']!+1;if(b.correct)row['recent_correct']=row['recent_correct']!+1;if(includeDiagnosis&&a.correct&&!b.correct&&b.at.difference(a.at).inDays>=1){final sig=jsonDecode(a.signature) as List;if(sig[1] is String&&sig[2] is List)row['delayed_repeat_miss']=(row['delayed_repeat_miss']??0)+1;}if(includeDiagnosis&&!a.correct&&!b.correct){row['repeat_miss']=(row['repeat_miss']??0)+1;final key=a.discrepancy;if(key!=null&&key==b.discrepancy)row[key]=(row[key]??0)+1;}
    }
    return result;
  }
  /// Modest course-level boost, never displacing imminent deadlines by itself.
  static void enrich(List<Map<String,dynamic>> candidates,List<Map<String,dynamic>> insights){
    final byCourse={for(final r in insights)text(r['course_id']):r};
    for(final row in candidates){
      final insight=byCourse[text(row['course_id'])];if(insight==null)continue;
      final priority=row['priority'];if(priority is! int)continue;
      final p=insight['priority'] as int;
      final boost=p>=84?8:p>=65?5:p>=55?3:0;
      if(boost>0&&priority<89&&row['kind']!='task'&&row['kind']!='m02_rescue')row['priority']=math.min(89,priority+boost);
      row['coaching_reason']=insight['next_action'];
    }
  }
}
