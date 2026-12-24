import 'academic_revision_cache_r98.dart';
import 'academic_retention_r99.dart';
import 'academic_m02_rules.dart';
import 'academic_autopilot_m02.dart';

/// Scored practice and recall remain separate observations. Only compact
/// question identifiers/topic/outcomes are retained from the online catalogue.
class RevisionM02 {
  static List<Map<String,dynamic>> attempts(Map<String,dynamic> practice)=>[
    ...AcademicM02Rules.maps(practice['attempts']),...AcademicM02Rules.maps(practice['shared_attempts'])];
  static List<Map<String,dynamic>> adaptiveRows(Map<String,dynamic> practice,DateTime now,int? days,Set<String> active){
    if(days==0)return [];// Original scores remain unchanged.
    final ids=(practice['adaptive_exclusions'] is List?(practice['adaptive_exclusions'] as List).whereType<String>():const <String>[]).toSet();
    final out=<Map<String,dynamic>>[];final seen=<String>{};for(final a in attempts(practice)){final at=DateTime.tryParse('${a['created_at']}'),id=a['id'],rows=AcademicM02Rules.maps(a['results']);if(id is! String||id.isEmpty||!seen.add(id)||at==null||at.isAfter(now)||days!=null&&at.isBefore(now.subtract(Duration(days:days)))||a['deleted']==true||a['archived']==true||a['is_deleted']==true||a['is_deleted']==1||rows.isEmpty||rows.any((r)=>!active.contains(r['course_id'])))continue;out.add({'id':id,'created_at':a['created_at'],'correct':a['correct'],'total':a['total'],'excluded':ids.contains(id)});}return out;
  }
  static List<Map<String,dynamic>> adaptiveAttempts(Map<String,dynamic> practice){final ids=(practice['adaptive_exclusions'] is List?(practice['adaptive_exclusions'] as List).whereType<String>():const <String>[]).toSet();return attempts(practice).where((r)=>!ids.contains(r['id'])).toList();}
  static Map<String,dynamic> setAdaptive(Map<String,dynamic> practice,String? id,bool exclude,DateTime now,int? days,Set<String> active){final eligible=adaptiveRows(practice,now,days,active).map((r)=>r['id'] as String).toSet(),existing=attempts(practice).map((r)=>r['id']).whereType<String>().toSet(),ids=(practice['adaptive_exclusions'] is List?(practice['adaptive_exclusions'] as List).whereType<String>():const <String>[]).where(existing.contains).toSet();if(id==null){ids.removeAll(eligible);}else{if(!eligible.contains(id))throw StateError('Evidence outside current scope');if(exclude){ids.add(id);}else{ids.remove(id);}}return {...practice,'adaptive_exclusions':ids.toList()};}
  static Map<String,dynamic> compactShared(Map<String,dynamic> result, Map<int,String> courseMap, DateTime now){
    final rows=AcademicM02Rules.maps(result['results']);
    if(rows.isEmpty||rows.length>10||result['total']!=rows.length)throw const FormatException('Invalid shared practice result');
    final seen=<int>{};final out=<Map<String,dynamic>>[];
    for(final r in rows){
      final id=r['id'];final course=r['course_id'];
      if(id is! int||course is! int||!seen.add(id)||r['correct'] is! bool)throw const FormatException('Invalid question evidence');
      final local=courseMap[course];
      if(local==null)continue;
      out.add({'question_id':'institutional:$id','course_id':local,'course_code':r['course_code'],'course_name':r['course_name'],'topic':r['topic'],'correct':r['correct']});
    }
    if(out.isEmpty)throw StateError('Map a registered course to your local course first.');
    return {'id':'institutional-${now.microsecondsSinceEpoch}','created_at':now.toUtc().toIso8601String(),'total':out.length,'correct':out.where((r)=>r['correct']==true).length,'results':out};
  }
  /// Reorder only a server-authorized fetched page; never select extra IDs,
  /// change scoring or persist question contents. With no mapped evidence retain
  /// the server's catalogue order exactly.
  static List<Map<String,dynamic>> institutionalOrder(List<Map<String,dynamic>> page,List<Map<String,dynamic>> attempts,String course,DateTime now,int? historyDays){
    if(course.isEmpty)return List.of(page);
    final cutoff=historyDays==null?null:now.subtract(Duration(days:historyDays.clamp(1,3650).toInt()));
    final observed=AcademicRetentionR99.observations(attempts,now,cutoff:cutoff).where((r)=>r['course_id']==course&&'${r['question_id']}'.startsWith('institutional:')).toList();
    if(observed.isEmpty)return List.of(page);
    final model=AcademicRetentionR99.fitObservations(observed);
    final last=<String,Map<String,dynamic>>{},intervals=<String,int>{};
    for(final r in observed){final id=r['question_id'] as String;last[id]=r;intervals[id]=AcademicM02Rules.interval(r['correct']==true?'Good':'Again',intervals[id]??0);}
    int band(Map<String,dynamic> q){final id='institutional:${q['id']}',r=last[id];if(r==null)return 2;if(r['correct']==false)return 0;
      final due=(r['observed'] as DateTime).add(Duration(days:AcademicRetentionR99.interval(model,intervals[id]!)));return due.isAfter(now)?3:1;}
    final indexed=page.asMap().entries.toList()..sort((a,b){final c=band(a.value).compareTo(band(b.value));return c!=0?c:a.key.compareTo(b.key);});
    return indexed.map((e)=>e.value).toList();
  }
  /// Keep the newest observation per question, not per topic. A correct
  /// answer to question A must never clear an outstanding mistake on B.
  /// Successful practice has a later maintenance review, not a weak label.
  static List<Map<String,dynamic>> dueItems(List<Map<String,dynamic>> recall,List<Map<String,dynamic>> attempts,Map<String,dynamic> bank,DateTime now,{bool includeMaintenance=false,DateTime? dueBy}){
    // The expensive schedule changes only when evidence or its time eligibility
    // changes. Due filtering remains exact at every call, including sub-minute deadlines.
    bool eligible(Object? value){final at=DateTime.tryParse('$value');return at!=null&&!at.isAfter(now);}
    final timeState=<bool>[
      for(final r in recall) ...[eligible(r['created_at']),eligible(r['reviewed_at'])],
      for(final r in recall) if(bank['${r['id']??''}'] is Map) eligible((bank['${r['id']??''}'] as Map)['reviewed_at']),
      for(final a in attempts) eligible(a['created_at']),
    ];
    final schedule=AcademicRevisionCacheR98.memo('revision-schedule-r98',[recall,attempts,bank,timeState,now.timeZoneOffset.inSeconds],
      ()=>_schedule(recall,attempts,bank,now),AcademicRevisionCacheR98.cloneRows);
    final cutoff=dueBy??now;
    return schedule.where((r)=>(includeMaintenance||r['difficult']==true)&&!(r['due'] as DateTime).isAfter(cutoff)).toList();
  }
  // Shared read-only projection: a newer valid direct or bank review wins.
  static Map<String,dynamic> effectiveRecall(Map<String,dynamic> r,Map<String,dynamic> bank,DateTime now){
    final created=DateTime.tryParse('${r['created_at']}');
    if(created==null||created.isAfter(now))return {...r};
    final local=DateTime.tryParse('${r['reviewed_at']}');
    final localCurrent=local!=null&&!local.isBefore(created)&&!local.isAfter(now);
    final raw=bank['${r['id']??''}'];
    final reviewed=raw is Map?DateTime.tryParse('${raw['reviewed_at']}'):null;
    final useBank=raw is Map&&reviewed!=null&&!reviewed.isBefore(created)&&!reviewed.isAfter(now)&&(!localCurrent||reviewed.isAfter(local))&&{'Again','Hard','Good','Easy'}.contains(raw['rating']);
    if(useBank){final selected=raw;final rating=selected['rating'] as String;final due=DateTime.tryParse('${selected['due']}')??reviewed.add(Duration(days:AcademicM02Rules.interval(rating,0)));return {...r,'rating':rating,'effective_review_at':reviewed.toIso8601String(),'next_review_at':due.toIso8601String()};}
    return {...r,'effective_review_at':(localCurrent?local:created).toIso8601String()};
  }
  static List<Map<String,dynamic>> _schedule(List<Map<String,dynamic>> recall,List<Map<String,dynamic>> attempts,Map<String,dynamic> bank,DateTime now){
    final latest=<String,Map<String,dynamic>>{};
    void add(String key,Map<String,dynamic> row,DateTime at,bool difficult,DateTime due){
      if((row['topic']??'').toString().trim().isEmpty||at.isAfter(now))return;
      final prior=latest[key];if(prior!=null){final previous=prior['observed'] as DateTime;if(at.isBefore(previous)||(at==previous&&(!difficult||prior['difficult']==true)))return;}
      latest[key]={...row,'review_key':key,'observed':at,'due':due,'difficult':difficult};
    }
    for(final r in recall){
      final id='${r['id']??''}';final at=DateTime.tryParse('${r['created_at']}');
      final rating=r['rating'];if(id.isEmpty||at==null||at.isAfter(now)||!{'Again','Hard','Good','Easy'}.contains(rating))continue;
      final effective=effectiveRecall(r,bank,now);
      final reviewed=DateTime.tryParse('${effective['effective_review_at']}')??at;
      final reviewRating=effective['rating'] as String;
      final due=DateTime.tryParse('${effective['next_review_at']}')??reviewed.add(Duration(days:AcademicM02Rules.interval(reviewRating,0)));
      add('recall:${AcademicAutopilotM02.recallKey(r)}',effective,reviewed,{'Again','Hard'}.contains(reviewRating),due);
    }
    final history=AcademicRetentionR99.observations(attempts,now,forRevision:true);
    final byCourse=<String,List<Map<String,dynamic>>>{};
    for(final row in AcademicRetentionR99.observations(attempts,now)){(byCourse[row['course_id'] as String]??=[]).add(row);}
    final models=<String,Map<String,dynamic>>{for(final entry in byCourse.entries)entry.key:AcademicRetentionR99.fitObservations(entry.value)};
    final intervals=<String,int>{};final last=<String,DateTime>{};
    for(final r in history){
      final key="mock:${AcademicRetentionR99.identity(r)}";final at=r['observed'] as DateTime;
      // Duplicate/same-time observations must not inflate a review interval.
      if(last.containsKey(key)&&!at.isAfter(last[key]!))continue;
      last[key]=at;final weak=r['correct']==false;
      final interval=AcademicM02Rules.interval(weak?'Again':'Good',intervals[key]??0);intervals[key]=interval;
      add(key,r,at,weak,at.add(Duration(days:weak?interval:AcademicRetentionR99.interval(models[r['course_id']]??{},interval))));
    }
    final due=latest.values.toList();
    due.sort((a,b){final priority=(b['difficult']==true?1:0).compareTo(a['difficult']==true?1:0);return priority!=0?priority:(a['due'] as DateTime).compareTo(b['due'] as DateTime);});
    return due;
  }
  static List<Map<String,dynamic>> dueTopics(List<Map<String,dynamic>> recall,List<Map<String,dynamic>> attempts,Map<String,dynamic> bank,DateTime now,{bool includeMaintenance=false,DateTime? dueBy}){
    final seen=<String>{};return dueItems(recall,attempts,bank,now,includeMaintenance:includeMaintenance,dueBy:dueBy).where((r)=>seen.add(AcademicAutopilotM02.topicKey(r))).toList();
  }
}
