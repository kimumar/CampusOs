import 'dart:math' as math;

/// Local study decisions; ratings are self-assessments, not measured grades.
class AcademicM02Rules {
  static String day(DateTime date) => '${date.year.toString().padLeft(4,'0')}-${date.month.toString().padLeft(2,'0')}-${date.day.toString().padLeft(2,'0')}';
  static int interval(String rating, int previous) {
    switch (rating) {
      case 'Again': return 1;
      case 'Hard': return math.min(60, math.max(2, ((previous > 0 ? previous : 2)*1.3).round()));
      case 'Good': return math.min(60, math.max(4, (previous > 0 ? previous : 2)*2));
      case 'Easy': return math.min(60, math.max(7, ((previous > 0 ? previous : 3)*2.5).round()));
      default: throw ArgumentError('Invalid rating');
    }
  }
  static List<Map<String,dynamic>> maps(Object? value) => value is List ? value.whereType<Map>().map((x)=>Map<String,dynamic>.from(x)).toList() : [];

  static List<Map<String,dynamic>> remainingTopics(Map<String,dynamic> plan, Set<String> done, {Map<String,int> timedMinutes = const {}}) {
    final completed = <String,int>{};
    for (final d in maps(plan['schedule'])) {
      for (final b in maps(d['blocks'])) {
        final id = b['topic_id'].toString();
        final minutes = b['minutes'] as int;
        final credit = done.contains(b['block_key']) ? minutes : math.min(minutes,math.max(0,timedMinutes[b['block_key']]??0));
        completed[id] = (completed[id] ?? 0) + credit;
      }
    }
    return maps(plan['topics']).map((t) {
      final left = math.max(0,(t['estimated_minutes'] as int) - (completed[t['id'].toString()] ?? 0));
      return <String,dynamic>{'id':t['id'],'topic':t['topic'],'course_code':t['course_code'],'course_name':t['course_name'],'exam_date':t['exam_date'],'credit_units':t['credit_units'],'difficulty':t['difficulty'],'estimated_minutes':left};
    }).where((t)=>(t['estimated_minutes'] as int)>0).toList();
  }

  static Map<String,int> rescueAvailability(Object? raw){
    if(raw is! Map)return {};
    return {for(final e in raw.entries)if(e.key is String&&DateTime.tryParse(e.key as String)!=null&&e.value is int&&(e.value as int)>=0&&(e.value as int)<=180)e.key as String:e.value as int};
  }
  /// Refuse stale exam plans. Older plans without exact bindings can only be
  /// recovered if course/date identifies exactly one current examination.
  static Map<String,dynamic>? currentExam(Map<String,dynamic> topic,List<Map<String,dynamic>> tasks,Map<String,dynamic> bindings,DateTime now){
    final bound=bindings[topic['id']?.toString()];
    final code=topic['course_code']?.toString()??'';
    final matches=tasks.where((t){
      final due=DateTime.tryParse('${t['due_at']??''}')?.toLocal();
      if(t['done']==true||t['deleted']==true||!{'exam','test'}.contains(t['kind'])||due==null||!due.isAfter(now)||day(due)!=topic['exam_date'])return false;
      return bound!=null?t['id']?.toString()==bound.toString()&&(t['course_code']?.toString()??'')==code:code.isNotEmpty&&t['course_code']?.toString()==code;
    }).toList();
    return matches.length==1?matches.single:null;
  }
  static bool rescueCurrent(List<Map<String,dynamic>> topics,List<Map<String,dynamic>> tasks,Object? bindings,DateTime now){
    final map=bindings is Map?Map<String,dynamic>.from(bindings):<String,dynamic>{};
    return topics.isNotEmpty&&topics.every((t)=>currentExam(t,tasks,map,now)!=null);
  }

  /// Evidence must be explicitly tied to this generation of the rescue plan.
  /// Ignore ordinary study sessions, future timestamps, zero minutes, and
  /// duplicate session IDs. Never treat a checkbox as timed evidence.
  static Map<String,int> timedRescueMinutes(Map<String,dynamic> plan,String planKey,
      List<Map<String,dynamic>> sessions,DateTime now){
    if(planKey.isEmpty)return <String,int>{};
    final targets=<String,int>{};
    for(final d in maps(plan['schedule'])){
      for(final b in maps(d['blocks'])){
        final key=b['block_key'];final n=b['minutes'];
        if(key is String&&n is int&&n>0)targets[key]=n;
      }
    }
    final totals=<String,int>{};final seen=<String>{};
    final prefix='m02-rescue::$planKey::';
    for(final r in sessions){
      final id=r['id'];final mission=r['mission_id'];final n=r['timed_minutes'];
      final finished=DateTime.tryParse('${r['finished_at']??''}');
      if(id is! String||id.isEmpty||mission is! String||!mission.startsWith(prefix)||n is! int||n<=0||n>1440||finished==null||finished.isAfter(now))continue;
      final block=mission.substring(prefix.length);
      if(!targets.containsKey(block)||!seen.add(id))continue;
      totals[block]=(totals[block]??0)+n;
    }
    return {for(final k in targets.keys) k:math.min(targets[k]!,totals[k]??0)};
  }

  static Set<String> timedRescueBlocks(Map<String,dynamic> plan,String planKey,List<Map<String,dynamic>> sessions,DateTime now){
    final totals=timedRescueMinutes(plan,planKey,sessions,now);
    return {for(final d in maps(plan['schedule'])) for(final b in maps(d['blocks'])) if(totals.containsKey(b['block_key'])&&(totals[b['block_key']]??0)>=(b['minutes'] as int)) b['block_key'].toString()};
  }
  static bool missedBlocks(Map<String,dynamic> plan,Set<String> completed,DateTime now)=>maps(plan['schedule']).any((d)=> (d['date']??'').toString().compareTo(day(now))<0 && maps(d['blocks']).any((b)=>!completed.contains(b['block_key'])));

  static String focus(int dayNumber) {
    if (dayNumber <= 7) return 'Build consistency: choose one manageable objective.';
    if (dayNumber <= 14) return 'Practise retrieval using Active Recall.';
    if (dayNumber <= 21) return 'Correct weak areas and revisit mistakes.';
    if (dayNumber <= 29) return 'Consolidate learning and explain key ideas.';
    return 'Reflect and choose a sustainable next step.';
  }

  static Map<String,int> dailyEvidence(String date, List<Map<String,dynamic>> study, List<Map<String,dynamic>> recall, {String Function(DateTime)? calendarDay}) {
    bool sameDay(Object? raw) { final time = DateTime.tryParse(raw?.toString() ?? ''); return time != null && (calendarDay?.call(time) ?? day(time.toLocal())) == date; }
    final ids = <String>{};
    var minutes = 0;
    for (final s in study) {
      final id = s['id']?.toString() ?? '';
      final value = s['timed_minutes'];
      if (id.isNotEmpty && sameDay(s['finished_at']) && value is int && value >= 0 && ids.add(id)) { minutes += value; }
    }
    ids.clear();
    for (final r in recall) {
      final id = r['id']?.toString() ?? '';
      if (id.isNotEmpty && sameDay(r['created_at'])) ids.add(id);
    }
    return {'minutes':minutes,'recall':ids.length};
  }
}
