import 'dart:convert';
import 'academic_revision_cache_r98.dart';
import 'academic_topic_discovery_r121.dart';
import 'academic_autopilot_m02.dart';
import 'academic_insights_r88.dart';
import 'academic_m02_rules.dart';
import 'revision_m02.dart';
import 'academic_retention_r99.dart';

/// Derived private academic memory. Rebuild from account-scoped source records;
/// never duplicate note bodies, infer grades, or treat a suggestion as activity.
class AcademicBrainR89 {
  static String text(Object? value)=>AcademicInsightsR88.text(value);
  static bool live(Map<String,dynamic> r)=>r['deleted']!=true&&r['is_deleted']!=true&&r['is_deleted']!=1&&r['archived']!=true;
  static Set<String> activeCourseIds(List<Map<String,dynamic>> courses){
    final deletedIds=courses.where((c)=>!live(c)).map((c)=>text(c['id'])).toSet();
    return courses.where((c)=>live(c)&&text(c['id']).isNotEmpty&&!deletedIds.contains(text(c['id']))).map((c)=>text(c['id'])).toSet();
  }
  static DateTime cutoff(DateTime now,int? days)=>days==null?DateTime.utc(1970):now.subtract(Duration(days:days.clamp(1,3650).toInt()));
  static Map<String,dynamic> memory({required List<Map<String,dynamic>> courses,required List<Map<String,dynamic>> tasks,required List<Map<String,dynamic>> sessions,required List<Map<String,dynamic>> recall,required List<Map<String,dynamic>> attempts,required Map<String,dynamic> bank,required DateTime now,required int? historyDays,List<Map<String,dynamic>> notes=const [],List<Map<String,dynamic>> questions=const [],List<Map<String,dynamic>> links=const []})=>AcademicRevisionCacheR98.memo('memory-r119',[courses,tasks,sessions,recall,attempts,bank,now,historyDays,notes,questions,links],()=>_memory(courses:courses,tasks:tasks,sessions:sessions,recall:recall,attempts:attempts,bank:bank,now:now,historyDays:historyDays,notes:notes,questions:questions,links:links),AcademicRevisionCacheR98.cloneMap);
  static Map<String,dynamic> _memory({required List<Map<String,dynamic>> courses,required List<Map<String,dynamic>> tasks,required List<Map<String,dynamic>> sessions,required List<Map<String,dynamic>> recall,required List<Map<String,dynamic>> attempts,required Map<String,dynamic> bank,required DateTime now,required int? historyDays,List<Map<String,dynamic>> notes=const [],List<Map<String,dynamic>> questions=const [],List<Map<String,dynamic>> links=const []}){
    final ids=activeCourseIds(courses);
    bool known(Map<String,dynamic> r)=>live(r)&&ids.contains(text(r['course_id']));
    final since=cutoff(now,historyDays);
    final s=AcademicInsightsR88.timed(sessions,now,since).where(known).toList();
    final r=AcademicInsightsR88.distinct(recall,'created_at',now,since).where(known).toList();
    final a=AcademicInsightsR88.distinct(attempts,'created_at',now,since,strictIdentity:true).where(live).map((row)=><String,dynamic>{...row,'results':AcademicM02Rules.maps(row['results']).where(known).toList()}).toList();
    final t=tasks.where(known).toList();
    final mastery=AcademicInsightsR88.topicEvidence(r,a,bank,now,historyDays:historyDays);
    final due=RevisionM02.dueItems(r,a,bank,now,includeMaintenance:true,dueBy:now.add(const Duration(days:60)));
    final nextReviews=<String,DateTime>{};
    final graph=<String,Map<String,dynamic>>{};
    void add(Map<String,dynamic> row,String source){
      if(!known(row)||text(row['topic']).isEmpty||text(row['topic']).length>160)return;
      final key=AcademicAutopilotM02.topicKey(row);
      if(!validLinkIdentity(key))return;
      final item=graph.putIfAbsent(key,()=>{'key':key,'course_id':text(row['course_id']),'topic':text(row['topic']),'sources':<String>[], 'weak':false,'distinct_questions':0});
      final sources=item['sources'] as List<String>;if(!sources.contains(source))sources.add(source);
    }
    for(final row in AcademicInsightsR88.distinct(notes,'updated_at',now,since).where((v)=>v['deleted']!=true)){add({...row,'topic':row['title']},'note title');}
    for(final row in s){add(row,'timed study');}
    final catalogue=<String,Map<String,dynamic>>{},conflicts=<String>{};
    for(final row in questions){final id=text(row['id']);if(id.isEmpty)continue;final old=catalogue[id];if(old!=null){try{if(jsonEncode(old)!=jsonEncode(row))conflicts.add(id);}catch(_){conflicts.add(id);}}catalogue[id]=row;}
    for(final entry in catalogue.entries){final row=entry.value;final date=row['created_at'];if(conflicts.contains(entry.key)||row['permission_confirmed']!=true||(date!=null&&AcademicInsightsR88.observed(date,now,DateTime.utc(1970))==null))continue;add(row,'private question');}
    for(final row in r){add(row,'recorded recall');}
    final scored=<String,({String topic,String signature,DateTime at,bool correct})>{},changed=<String>{};
    for(final attempt in a){final at=DateTime.tryParse(text(attempt['created_at']));if(at==null||!live(attempt))continue;for(final row in AcademicM02Rules.maps(attempt['results'])){final question=text(row['question']),options=row['options'],ci=row['correct_index'],chosen=row['chosen_index'],correct=row['correct'],id=text(row['question_id']);if(!known(row)||!live(row)||row['review_required']==true||question.isEmpty||id.isEmpty||options is! List||options.length!=4||options.any((v)=>v is! String)||ci is! int||ci<0||ci>3||chosen!=null&&(chosen is! int||chosen<0||chosen>3)||correct is! bool||correct!=(chosen==ci))continue;final topic=AcademicAutopilotM02.topicKey(row),key=jsonEncode([topic,id]),signature=jsonEncode([question,options,ci]),old=scored[key];if(old!=null&&(old.signature!=signature||old.at==at&&old.correct!=correct))changed.add(key);if(old==null||at.isAfter(old.at))scored[key]=(topic:topic,signature:signature,at:at,correct:correct);}}
    final counts=<String,List<int>>{};for(final entry in scored.entries){if(changed.contains(entry.key))continue;final r=entry.value,c=counts.putIfAbsent(r.topic,()=>[0,0]);c[0]++;if(!r.correct)c[1]++;}
    for(final row in mastery){add(row,'practice or recall');final item=graph[AcademicAutopilotM02.topicKey(row)];if(item!=null){item['weak']=row['needs_review']==true;item['distinct_questions']=row['unique_questions'];final evidence=counts[AcademicAutopilotM02.topicKey(row)];item['scored_prerequisite_signal']=evidence!=null&&evidence[0]>=3&&evidence[1]>=2;}}
    for(final row in due){final key=AcademicAutopilotM02.topicKey(row);final item=graph[key];final when=row['due'];if(item==null||when is! DateTime)continue;final old=nextReviews[key];if(old==null||when.isBefore(old))nextReviews[key]=when;if(!when.isAfter(now))item['review_due']=true;}
    for(final entry in nextReviews.entries){graph[entry.key]!['next_review_at']=entry.value.toIso8601String();}
    final validLinks=validatedLinks(graph.keys.toSet(),links);
    final coaching=AcademicInsightsR88.courses(courses:courses.where((c)=>ids.contains(text(c['id']))).toList(),tasks:t,sessions:s,recall:r,attempts:a,bank:bank,now:now,historyDays:historyDays);
    final topicsByCourse=<String,List<Map<String,dynamic>>>{},sessionsByCourse=<String,List<Map<String,dynamic>>>{},blockedByCourse=<String,List<Map<String,dynamic>>>{},weakSourceByCourse=<String,Set<String>>{};
    for(final node in graph.values){(topicsByCourse[text(node['course_id'])]??=<Map<String,dynamic>>[]).add(node);}
    for(final row in s){(sessionsByCourse[text(row['course_id'])]??=<Map<String,dynamic>>[]).add(row);}
    // Traverse confirmed chains only. A dependent course may need an earlier
    // weak foundation even when the intermediate topic has no scored evidence.
    final successors=<String,Set<String>>{};
    for(final link in validLinks){(successors[text(link['from'])]??=<String>{}).add(text(link['to']));}
    for(final entry in successors.entries){
      final from=graph[entry.key];if(from?['weak']!=true)continue;
      final seen=<String>{},affectedCourses=<String>{},pending=<String>[...entry.value];
      while(pending.isNotEmpty){final key=pending.removeLast();if(!seen.add(key))continue;
        final to=graph[key];if(to==null)continue;
        final course=text(to['course_id']);if(affectedCourses.add(course))(blockedByCourse[course]??=<Map<String,dynamic>>[]).add({'from':entry.key,'to':key});
        pending.addAll(successors[key]??const <String>{});
      }
      if(affectedCourses.isNotEmpty)(weakSourceByCourse[text(from!['course_id'])]??=<String>{}).add(entry.key);
    }
    for(final c in coaching){
      final id=text(c['course_id']);final topics=topicsByCourse[id]??<Map<String,dynamic>>[];
      final blocked=blockedByCourse[id]??<Map<String,dynamic>>[];
      final preferred=preferredMinutes(sessionsByCourse[id]??<Map<String,dynamic>>[],now);
      final nearest=DateTime.tryParse(text(c['nearest_deadline']));
      final upcoming=nearest!=null&&!nearest.isBefore(now)&&!nearest.isAfter(now.add(const Duration(days:14)));
      final reasons=<String>[];
      final current=c['weekly_minutes'] as int,prior=c['prior_week_minutes'] as int;
      if(upcoming&&prior>0&&current*2<prior)reasons.add('Deadline within 14 days and recorded study activity has declined.');
      if(upcoming&&(c['weak_topics'] as int)>0)reasons.add('Upcoming deadline with unresolved learning difficulties.');
      if(blocked.isNotEmpty)reasons.add('A student-linked prerequisite has unresolved difficulty.');
      if((weakSourceByCourse[id]??<String>{}).isNotEmpty&&blocked.isEmpty)reasons.add('A weak topic is a confirmed prerequisite for other material.');
      if(upcoming&&current==0&&(c['unique_questions'] as int)==0)reasons.add('Upcoming deadline; recent preparation evidence is limited.');
      c['outlook_signals']=reasons;c['upcoming_review_topics']=topics.where((v)=>v['next_review_at']!=null).length;c['preferred_minutes']=preferred;c['known_topics']=topics.length;
      c['prerequisite_topics']=blocked.map((v)=>graph[v['from']]!['topic']).toSet().toList();c['scored_prerequisite_topics']=blocked.where((v)=>graph[v['from']]!['scored_prerequisite_signal']==true).map((v)=>graph[v['from']]!['topic']).toSet().toList();
      c['prerequisite_keys']=(weakSourceByCourse[id]??<String>{}).toList();
      c['evidence_confidence']=(c['unique_questions'] as int)>=5?'Multiple distinct scored questions':current>0?'Activity recorded; scored evidence limited':'Limited observed evidence';
      if(reasons.isNotEmpty&&(c['priority'] as int)<76){c['priority']=76;c['status']='Preparation attention';}
      if(blocked.isNotEmpty&&(c['priority'] as int)<90)c['next_action']='Review student-confirmed prerequisite topics before dependent material';
    }
    coaching.sort((a,b){final p=(b['priority'] as int).compareTo(a['priority'] as int);return p!=0?p:text(a['course_id']).compareTo(text(b['course_id']));});
    return {'courses':coaching,'topics':graph.values.toList(),'mastery':mastery.where(known).toList(),'links':validLinks,'as_of':now.toUtc().toIso8601String()};
  }
  static bool validLinkIdentity(String value)=>value.trim()==value&&value.isNotEmpty&&value.runes.length<=240&&!value.toLowerCase().startsWith('data:')&&!value.runes.any((c)=>c<32);
  /// Conservative bound compatible with the server's ensure_ascii JSON size.
  static bool syncSizeAllowed(List<Map<String,dynamic>> links){
    final encoded=jsonEncode({'links':links});
    final units=encoded.runes.fold<int>(0,(n,c)=>n+(c<128?1:c<=65535?6:12));
    return links.length<=200&&units+8*links.length+16<=64*1024;
  }
  static List<Map<String,dynamic>> discoverTopics(List<Map<String,dynamic>> topics,List<Map<String,dynamic>> links)=>AcademicTopicDiscoveryR121.discover(topics,links);
  /// Directed edges are explicitly student-confirmed, never inferred from a title.
  /// Reject cycles, duplicates, unknown nodes and oversized input.
  static List<Map<String,dynamic>> validatedLinks(Set<String> nodes,List<Map<String,dynamic>> links) => AcademicRevisionCacheR98.memo(
    'links-r98',[nodes,links],()=>_validatedLinks(nodes,links),AcademicRevisionCacheR98.cloneRows);
  static List<Map<String,dynamic>> _validatedLinks(Set<String> nodes,List<Map<String,dynamic>> links){
    final result=<Map<String,dynamic>>[];final next=<String,Set<String>>{};
    bool reachable(String from,String to){final seen=<String>{};final pending=[from];while(pending.isNotEmpty){final key=pending.removeLast();if(key==to)return true;if(seen.add(key))pending.addAll(next[key]??<String>{});}return false;}
    for(final row in links.take(200)){
      final from=text(row['from']),to=text(row['to']);
      if(row['confirmed']!=true||!validLinkIdentity(from)||!validLinkIdentity(to)||from!=row['from']||to!=row['to']||from==to||!nodes.contains(from)||!nodes.contains(to)||next[from]?.contains(to)==true||reachable(to,from))continue;
      (next[from]??=<String>{}).add(to);result.add({'from':from,'to':to,'confirmed':true});
    }
    return result;
  }
  static int? preferredMinutes(List<Map<String,dynamic>> sessions,DateTime now){
    final rows=AcademicInsightsR88.timed(sessions,now,now.subtract(const Duration(days:28))).where((r)=>(r['timed_minutes'] as int)>0&&(r['timed_minutes'] as int)<=120).toList();
    if(rows.length<3||rows.map((r)=>AcademicAutopilotM02.dayKey(DateTime.parse(text(r['finished_at'])).toLocal())).toSet().length<2)return null;
    final values=rows.map((r)=>r['timed_minutes'] as int).toList()..sort();
    return (values[values.length~/2]/5).round().clamp(3,9).toInt()*5;
  }
  static void enrich(List<Map<String,dynamic>> candidates,List<Map<String,dynamic>> coaching){
    AcademicInsightsR88.enrich(candidates,coaching);
    final byCourse={for(final c in coaching)text(c['course_id']):c};
    for(final row in candidates){final c=byCourse[text(row['course_id'])];if(c==null)continue;
      if(row['kind']!='task'&&row['kind']!='m02_rescue'&&c['preferred_minutes'] is int)row['preferred_minutes']=c['preferred_minutes'];
      final keys=c['prerequisite_keys'];if(keys is List&&keys.contains(row['ref_id'])&&row['kind']=='m02_review'&&row['priority'] is int&&(row['priority'] as int)<89){row['priority']=89;row['coaching_reason']='Review a confirmed prerequisite with unresolved difficulty';}
      final signals=c['outlook_signals'];if(signals is List&&signals.isNotEmpty)row['coaching_reason']='${row['coaching_reason']??c['next_action']} · ${signals.first}';
    }
  }
  /// Adaptive practice: unresolved errors, due reviews, unseen items, then
  /// maintenance. Round-robin topics within each band prevents monopolization.
  static List<Map<String,dynamic>> selectQuestions(List<Map<String,dynamic>> questions,List<Map<String,dynamic>> attempts,DateTime now,{required int? historyDays,int limit=10}){
    final observed=AcademicRetentionR99.observations(attempts,now,cutoff:cutoff(now,historyDays));
    final last=<String,Map<String,dynamic>>{};final date=<String,DateTime>{},intervals=<String,int>{};
    String key(Map<String,dynamic> row,String id)=>jsonEncode([row['course_id'],id]);
    final byCourse=<String,List<Map<String,dynamic>>>{};
    for(final r in observed){final id=text(r['question_id']),k=key(r,id);last[k]=r;date[k]=r['observed'] as DateTime;intervals[k]=AcademicM02Rules.interval(r['correct']==true?'Good':'Again',intervals[k]??0);(byCourse[r['course_id'] as String]??=[]).add(r);}
    final models={for(final entry in byCourse.entries)entry.key:AcademicRetentionR99.fitObservations(entry.value)};
    final due=<String>{for(final k in last.keys)if(!date[k]!.add(Duration(days:AcademicRetentionR99.interval(models[last[k]!['course_id']]??{},intervals[k]!))).isAfter(now))k};
    final byBand=<int,Map<String,List<Map<String,dynamic>>>>{};final seen=<String>{};
    for(final raw in questions){if(raw['archived']==true||raw['deleted']==true||raw['is_deleted']==true||!seen.add(key(raw,text(raw['id']))))continue;Map<String,dynamic> q;try{q=AcademicAutopilotM02.validateQuestion(raw);}on FormatException{continue;}
      final k=key(q,text(q['id'])),topic=AcademicAutopilotM02.topicKey(q);
      final band=last[k]?['correct']==false?0:due.contains(k)?1:!last.containsKey(k)?2:3;
      ((byBand[band]??=<String,List<Map<String,dynamic>>>{})[topic]??=[]).add(q);
    }
    final out=<Map<String,dynamic>>[];final cap=limit.clamp(0,40).toInt();
    for(var band=0;band<4&&out.length<cap;band++){
      final groups=byBand[band];if(groups==null)continue;final keys=groups.keys.toList()..sort();
      for(final list in groups.values){list.sort((a,b){final ad=date[key(a,text(a['id']))],bd=date[key(b,text(b['id']))];if(ad!=null&&bd!=null&&ad!=bd)return ad.compareTo(bd);return text(a['id']).compareTo(text(b['id']));});}
      var round=0;while(out.length<cap){var added=false;for(final topic in keys){final list=groups[topic]!;if(round<list.length){out.add(list[round]);added=true;if(out.length==cap)break;}}if(!added)break;round++;}
    }
    return out;
  }
  /// Persist only date availability, not completed work or a stale generated plan.
  /// Dates are exact local calendar keys in the current fourteen-day horizon.
  static Map<String,int> currentOverrides(Object? raw,DateTime now){
    if(raw is! Map)return <String,int>{};
    final keys={for(var i=0;i<14;i++)AcademicAutopilotM02.dayKey(DateTime(now.year,now.month,now.day+i))};
    return {for(final entry in raw.entries)if(entry.key is String&&keys.contains(entry.key)&&entry.value is int&&(entry.value==0||(entry.value>=15&&entry.value<=240)))entry.key as String:entry.value as int};
  }
  /// A rolling preview, never a completion record. One-off tasks get a single
  /// suggested block; repeatable revision/notes/exam prep are spaced by 2 days.
  static Map<String,dynamic> horizon({required DateTime now,required int days,required int budget,required int start,required int end,required List<Map<String,dynamic>> lectures,required List<List<int>> commitments,required List<Map<String,dynamic>> Function(DateTime) candidates,Map<String,int> overrides=const {}}){
    if(days<1||days>14||budget<15||budget>240||start<0||end>1440||end-start<15||overrides.values.any((v)=>v<0||v>240))throw ArgumentError('Invalid planning capacity');
    final plans=<Map<String,dynamic>>[];final last=<String,int>{};var scheduled=0,capacity=0;
    for(var i=0;i<days;i++){
      final day=DateTime(now.year,now.month,now.day+i);final date=AcademicAutopilotM02.dayKey(day);final available=overrides[date]??budget;capacity+=available;
      if(available<15){plans.add({'date':date,'blocks':<Map<String,dynamic>>[],'scheduled_minutes':0,'unused_minutes':available});continue;}
      String identity(Map<String,dynamic> r){final id=text(r['id']);return id.startsWith('$date::')?id.substring(date.length+2):id;}
      bool oneOff(Map<String,dynamic> r)=>r['kind']=='task'&&!{'exam','test'}.contains(r['task_kind'])||r['kind']=='m02_rescue';
      final rows=candidates(day).where((r){final key=identity(r);return key.isNotEmpty&&text(r['id']).isNotEmpty&&r['done']!=true&&(!last.containsKey(key)||(!oneOff(r)&&i-last[key]!>=2));}).toList();
      // Urgent recorded deadlines get the earliest feasible gaps before
      // discretionary work. Within the same-day deadline group use time order.
      DateTime? dueToday(Map<String,dynamic> row){
        final due=DateTime.tryParse(text(row['deadline_at']))?.toLocal();
        return due!=null&&due.isAfter(now)&&AcademicAutopilotM02.dayKey(due)==date?due:null;
      }
      final rank={for(var j=0;j<rows.length;j++)rows[j]:j};
      rows.sort((a,b){final x=dueToday(a),y=dueToday(b);
        if(x!=null&&y!=null){final cmp=x.compareTo(y);if(cmp!=0)return cmp;}
        else if(x!=null)return -1;else if(y!=null)return 1;
        return rank[a]!.compareTo(rank[b]!);
      });
      final plan=AcademicAutopilotM02.schedule(rows,lectures,day,now,available,availableStart:start,availableEnd:end,commitments:commitments);
      for(final r in AcademicM02Rules.maps(plan['blocks'])){last[identity(r)]=i;}
      scheduled+=plan['scheduled_minutes'] as int;plans.add(plan);
    }
    return {'days':plans,'scheduled_minutes':scheduled,'capacity_minutes':capacity,'unused_minutes':capacity-scheduled};
  }
}
