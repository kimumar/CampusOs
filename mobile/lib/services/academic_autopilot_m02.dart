import 'activity_forecast_r101.dart';
import 'academic_revision_cache_r98.dart';
import 'dart:math' as math;

/// Offline deterministic coaching. Self-ratings and scored practice are separate
/// evidence types; neither is a university grade or a prediction of CGPA.
class AcademicAutopilotM02 {
  static String _text(Object? value) => value?.toString().trim() ?? '';
  static String dayKey(DateTime d) => '${d.year.toString().padLeft(4,'0')}-${d.month.toString().padLeft(2,'0')}-${d.day.toString().padLeft(2,'0')}';
  static String topicKey(Map<String,dynamic> r) => '${_text(r['course_id']).isNotEmpty ? _text(r['course_id']) : _text(r['course_code']).toLowerCase()}::${_text(r['topic']).toLowerCase()}';

  static String recallKey(Map<String,dynamic> r){
    final question=_text(r['question']).toLowerCase().replaceAll(RegExp(r'\s+'),' ');
    return '${topicKey(r)}::${question.isEmpty?_text(r['id']):question}';
  }

  static List<Map<String,dynamic>> mastery(List<Map<String,dynamic>> recall,
      List<Map<String,dynamic>> attempts, DateTime now, {int? historyDays = 30}) {
    final cutoff=historyDays==null?null:now.subtract(Duration(days:historyDays));
    bool inWindow(Object? raw){final at=DateTime.tryParse(_text(raw));return at!=null&&!at.isAfter(now)&&(cutoff==null||!at.isBefore(cutoff));}
    bool observed(Object? raw){final at=DateTime.tryParse(_text(raw));return at!=null&&!at.isAfter(now);}
    final timeState=<bool>[for(final r in recall) ...[inWindow(r['created_at']),observed(r['effective_review_at'])],for(final a in attempts) inWindow(a['created_at'])];
    return AcademicRevisionCacheR98.memo('mastery-r98',[recall,attempts,historyDays,timeState,now.timeZoneOffset.inSeconds],()=>_mastery(recall,attempts,now,historyDays:historyDays),AcademicRevisionCacheR98.cloneRows);
  }
  static List<Map<String,dynamic>> _mastery(List<Map<String,dynamic>> recall,
      List<Map<String,dynamic>> attempts, DateTime now, {int? historyDays = 30}) {
    final rows=<String,Map<String,dynamic>>{};
    final seen=<String>{};
    final latestScored=<String,({String topic,DateTime at,bool correct})>{};
    final latestRecall=<String,({String topic,DateTime at,bool hard})>{};
    Map<String,dynamic> group(Map<String,dynamic> r)=>rows.putIfAbsent(topicKey(r),()=>{
      'topic':_text(r['topic']),'course_id':_text(r['course_id']), 'course_code':_text(r['course_code']), 'course_name':_text(r['course_name']),
      'recall_count':0,'hard_count':0,'scored_count':0,'correct_count':0});
    bool recent(Object? raw){final d=DateTime.tryParse(_text(raw));return d!=null&&!d.isAfter(now)&&(historyDays==null||!d.isBefore(now.subtract(Duration(days:historyDays))));}
    for(final r in recall){
      final id=_text(r['id']);final rating=_text(r['rating']);
      if(id.isEmpty||_text(r['topic']).isEmpty||!recent(r['created_at'])||!{'Again','Hard','Good','Easy'}.contains(rating)||!seen.add('r:$id'))continue;
      final g=group(r);g['recall_count']=(g['recall_count'] as int)+1;
      final hard={'Again','Hard'}.contains(rating);
      if(hard)g['hard_count']=(g['hard_count'] as int)+1;
      final created=DateTime.parse(_text(r['created_at']));final reviewed=DateTime.tryParse(_text(r['effective_review_at']));
      final at=reviewed!=null&&!reviewed.isBefore(created)&&!reviewed.isAfter(now)?reviewed:created;final topic=topicKey(r);
      final key=recallKey(r);
      final last=latestRecall[key];
      if(last==null||at.isAfter(last.at)||(at==last.at&&hard))latestRecall[key]=(topic:topic,at:at,hard:hard);
    }
    for(final a in attempts){
      final id=_text(a['id']);if(id.isEmpty||!recent(a['created_at'])||!seen.add('a:$id'))continue;
      final results=a['results'];if(results is! List)continue;
      final questions=<String>{};
      for(final raw in results.whereType<Map>()){
        final r=Map<String,dynamic>.from(raw);final q=_text(r['question_id']);
        if(q.isEmpty||_text(r['topic']).isEmpty||r['correct'] is! bool||!questions.add(q))continue;
        final g=group(r);g['scored_count']=(g['scored_count'] as int)+1;
        if(r['correct']==true)g['correct_count']=(g['correct_count'] as int)+1;
        final at=DateTime.parse(_text(a['created_at']));final key='${topicKey(r)}::$q';
        final previous=latestScored[key];final correct=r['correct']==true;
        if(previous==null||at.isAfter(previous.at)||(at==previous.at&&!correct))latestScored[key]=(topic:topicKey(r),at:at,correct:correct);
      }
    }
    final scoredByTopic=<String,List<({String topic,DateTime at,bool correct})>>{};
    for(final item in latestScored.values){(scoredByTopic[item.topic]??=[]).add(item);}
    final hardTopics=latestRecall.values.where((r)=>r.hard).map((r)=>r.topic).toSet();
    for(final entry in rows.entries){
      final g=entry.value;
      final n=g['scored_count'] as int;final c=g['correct_count'] as int;
      g['practice_accuracy']=n==0?null:(100*c/n).round();
      final distinct=scoredByTopic[entry.key]??[];
      final outstanding=distinct.where((v)=>!v.correct).length;
      g['unique_questions']=distinct.length;
      g['latest_question_accuracy']=distinct.isEmpty?null:(100*(distinct.length-outstanding)/distinct.length).round();
      g['outstanding_questions']=outstanding;
      g['needs_review']=outstanding>0||hardTopics.contains(entry.key);
      g['evidence_note']=distinct.length<3?'Limited distinct scored evidence': 'Multiple distinct practice questions';
    }
    return rows.values.toList()..sort((a,b){final weak=(b['needs_review']==true?1:0).compareTo(a['needs_review']==true?1:0);return weak!=0?weak:_text(a['topic']).compareTo(_text(b['topic']));});
  }

  /// Reoffer missed work only if the underlying current activity still exists.
  /// No resurrection of deleted/completed tasks or expired exam plans.
  static void carryForward(List<Map<String,dynamic>> candidates,List<Map<String,dynamic>> past){
    final missed=<String>{};final observed=<String>{};
    for(final p in past){
      final id=_text(p['id']);final split=id.indexOf('::');
      if(split>0&&observed.add(id.substring(split+2))&&p['done']!=true)missed.add(id.substring(split+2));
    }
    for(final c in candidates){
      final id=_text(c['id']);final split=id.indexOf('::');
      if(split>0&&missed.contains(id.substring(split+2))){
        c['priority']=math.min(100,((c['priority'] as num?)?.toInt()??0)+12);
        c['catch_up']=true;
      }
    }
  }

  /// Budget is student-selected, not inferred. Fit 15–45 minute blocks in
  /// free gaps after the current time, avoiding overlapping lecture periods.
  static Map<String,dynamic> schedule(List<Map<String,dynamic>> priorities,
      List<Map<String,dynamic>> lectures, DateTime day, DateTime now,int budget,{int availableStart=420,int availableEnd=1320,List<List<int>> commitments=const []}){
    if(budget<15||budget>240)throw ArgumentError('Choose 15–240 study minutes.');
    if(availableStart<0||availableEnd>1440||availableEnd-availableStart<15)throw ArgumentError('Choose a valid study window.');
    final calendarDay=DateTime(day.year,day.month,day.day);
    final todayStart=DateTime(now.year,now.month,now.day);
    if(calendarDay.isBefore(todayStart))throw ArgumentError('Choose today or a future study day.');
    final today=dayKey(day)==dayKey(now);
    var cursor=today?math.max(availableStart,now.hour*60+now.minute+1):availableStart;
    final end=availableEnd;
    if(commitments.any((c)=>c.length!=2||c[0]<0||c[1]>1440||c[0]>=c[1]))throw ArgumentError('Review malformed commitments before planning.');
    final occupied=<List<int>>[for(final c in commitments) [c[0],c[1]]];
    for(final l in lectures){
      if(l['day']!=day.weekday)continue;
      final s=l['start_minute'];final e=l['end_minute'];
      if(s is int&&e is int&&s>=0&&e<=1440&&s<e){occupied.add([s,e]);}else{throw ArgumentError('Review invalid timetable times before planning.');}
    }
    occupied.sort((a,b)=>a[0].compareTo(b[0]));
    final gaps=<List<int>>[];
    for(final b in occupied){
      if(b[1]<=cursor)continue;
      if(b[0]>cursor&&cursor<end)gaps.add([cursor,math.min(end,b[0])]);
      cursor=math.max(cursor,b[1]);
    }
    if(cursor<end)gaps.add([cursor,end]);
    final blocks=<Map<String,dynamic>>[];final skipped=<Map<String,dynamic>>[];var remaining=budget;
    final selected=<String>{};
    for(final p in priorities){
      final id=_text(p['id']);
      if(p['done']==true||id.isEmpty||!selected.add(id))continue;
      final rawDeadline=DateTime.tryParse(_text(p['deadline_at']))?.toLocal();
      if(rawDeadline==null&&(_text(p['deadline_at']).isNotEmpty||{'exam','test'}.contains(p['task_kind']))){skipped.add({...p,'unscheduled_reason':'Missing or invalid recorded deadline'});continue;}
      // Overdue assignments may still be recovered. An exam or future due
      // task cannot be scheduled after its recorded deadline.
      final hardDeadline=rawDeadline!=null&&(rawDeadline.isAfter(now)||p['task_kind']=='exam'||p['task_kind']=='test');
      final deadlineDay=rawDeadline==null?null:DateTime(rawDeadline.year,rawDeadline.month,rawDeadline.day);
      if(hardDeadline&&deadlineDay!.isBefore(calendarDay)){skipped.add({...p,'unscheduled_reason':'Recorded deadline has passed for this planning date'});continue;}
      final deadlineMinute=hardDeadline&&deadlineDay==calendarDay?rawDeadline.hour*60+rawDeadline.minute:end;
      final idx=gaps.indexWhere((g)=>math.min(g[1],deadlineMinute)-g[0]>=15);
      if(idx<0||remaining<15){skipped.add({...p,'unscheduled_reason':remaining<15?'Study budget exhausted':hardDeadline?'No available block before recorded deadline':'No available study block'});continue;}
      final g=gaps[idx];
      final preferred=p['preferred_minutes'];
      final target=preferred is int?preferred.clamp(15,45).toInt():45;
      final minutes=math.min(target,math.min(remaining,math.min(g[1],deadlineMinute)-g[0]));
      blocks.add({...p,if(rawDeadline!=null&&!hardDeadline)'overdue_recovery':true,'start_minute':g[0],'end_minute':g[0]+minutes,'planned_minutes':minutes});
      g[0]+=minutes;remaining-=minutes;
    }
    return {'date':dayKey(day),'blocks':blocks,'unscheduled':skipped,'scheduled_minutes':budget-remaining,'unused_minutes':remaining};
  }

  static String reviewCoverage(Map<String,dynamic> preview,int budget){
    final blocks=preview['blocks'],unscheduled=preview['unscheduled'],scheduled=preview['scheduled_minutes'];if(budget<15||budget>240||blocks is! List||unscheduled is! List||scheduled is! int||scheduled<0||scheduled>budget)throw ArgumentError('Invalid planning coverage');
    final short=blocks.where((b)=>b is Map&&b['preferred_minutes'] is int&&b['planned_minutes'] is int&&(b['planned_minutes'] as int)<(b['preferred_minutes'] as int)).length;
    return '$scheduled/$budget requested minutes scheduled; ${budget-scheduled} not allocated. ${unscheduled.length} selected items without a block; $short shortened blocks. Review omissions and deadlines before confirming. This is schedule coverage, not predicted grades.';
  }
  /// Trend from actual completed, timed sessions. No assumed future grades.
  static Map<String,int>? studyForecast(List<Map<String,dynamic>> sessions,DateTime now,{int? historyDays,Set<String>? activeCourseIds}) => AcademicRevisionCacheR98.memo<Map<String,int>?>(
    'forecast-r122', [for(final s in sessions) [s['id'],s['finished_at'],s['timed_minutes'],s['course_id'],s['deleted'],s['is_deleted'],s['archived']],DateTime(now.toLocal().year,now.toLocal().month,now.toLocal().day),now.toLocal().timeZoneOffset.inSeconds,historyDays,activeCourseIds,if(historyDays!=null) now], () => _studyForecast(sessions,now.toLocal(),historyDays,activeCourseIds), (v)=>v==null?null:Map<String,int>.of(v));
  static Map<String,int>? _studyForecast(List<Map<String,dynamic>> sessions,DateTime now,int? historyDays,Set<String>? activeCourseIds){
    final today=DateTime(now.year,now.month,now.day);
    final historyStart=DateTime(today.year,today.month,today.day-84);
    final cutoff=historyDays==null?historyStart:now.subtract(Duration(days:historyDays.clamp(1,84).toInt()));
    final byId=<String,Map<String,dynamic>>{},conflicted=<String>{};
    final daily=<String,int>{};
    bool differs(Map<String,dynamic> a,Map<String,dynamic> b)=>['finished_at','timed_minutes','course_id','deleted','is_deleted','archived'].any((k)=>a[k]!=b[k]);
    for(final s in sessions){
      final id=_text(s['id']);final date=DateTime.tryParse(_text(s['finished_at']))?.toLocal();final minutes=s['timed_minutes'];
      if(id.isEmpty||date==null||date.isBefore(historyStart)||date.isBefore(cutoff)||!date.isBefore(today))continue;
      final old=byId[id];
      if(old!=null&&!identical(old,s)&&differs(old,s))conflicted.add(id);
      byId[id]=s;
      if(s['deleted']==true||s['is_deleted']==true||s['is_deleted']==1||s['archived']==true||minutes is! int||minutes<=0||minutes>1440)conflicted.add(id);
    }
    // An out-of-window or malformed duplicate must not validate a conflicting ID.
    for(final s in sessions){final id=_text(s['id']);final old=byId[id];if(old!=null&&!identical(old,s)&&differs(old,s))conflicted.add(id);}
    for(final entry in byId.entries){
      if(conflicted.contains(entry.key))continue;
      final course=_text(entry.value['course_id']);
      if(activeCourseIds!=null&&course.isNotEmpty&&!activeCourseIds.contains(course))continue;
      final row=entry.value,key=dayKey(DateTime.parse(_text(row['finished_at'])).toLocal());
      daily[key]=(daily[key]??0)+(row['timed_minutes'] as int);
    }
    // Impossible daily totals are not silently converted into valid evidence.
    final invalidDay=daily.values.any((minutes)=>minutes>1440);
    daily.removeWhere((_,minutes)=>minutes>1440);
    final weeks=List<int>.filled(12,0);var observed=0;var recentDays=0;var allActive=0;var oldest=0;
    for(var offset=1;offset<=84;offset++){
      final day=DateTime(today.year,today.month,today.day-offset);final n=daily[dayKey(day)]??0;
      weeks[(offset-1)~/7]+=n;
      if(n>0){allActive++;oldest=offset;}
      if(n>0&&offset<=14)observed++;
      if(n>0&&offset<=7)recentDays++;
    }
    if(observed<3&&allActive<14&&!invalidDay)return null;
    final recent=weeks[0],prior=weeks[1];
    // Exclude even the partially observed oldest week, rather than treating
    // pre-record days as zero observations. History contains only complete bins.
    final observedWeeks=oldest~/7;
    var completeActive=0;
    for(var offset=1;offset<=observedWeeks*7;offset++){
      if((daily[dayKey(DateTime(today.year,today.month,today.day-offset))]??0)>0)completeActive++;
    }
    final calibrated=invalidDay?<String,int>{'forecast_status':ActivityForecastR101.invalidEvidence}:
      observed<3?<String,int>{'forecast_status':ActivityForecastR101.staleEvidence}:
      ActivityForecastR101.assess(weeks.take(observedWeeks).toList().reversed.toList(),completeActive);
    return {'recent_minutes':recent,'prior_minutes':prior,'next_week_at_current_pace':recent,'observed_days':observed,
      'recent_active_days':recentDays,'observed_week_low':math.min(recent,prior),'observed_week_high':math.max(recent,prior),
      'recent_weighted_minutes':((2*recent+prior)/3).round(),...calibrated};
  }

  static Map<String,dynamic> validateQuestion(Map<String,dynamic> raw){
    final options=raw['options'];final correct=raw['correct_index'];
    if(raw['permission_confirmed']!=true||_text(raw['id']).isEmpty||_text(raw['course_id']).isEmpty||
        _text(raw['topic']).isEmpty||_text(raw['topic']).length>160||_text(raw['question']).isEmpty||_text(raw['question']).length>2000||
        _text(raw['source']).isEmpty||_text(raw['source']).length>500||_text(raw['explanation']).isEmpty||_text(raw['explanation']).length>2000||
        options is! List||options.length!=4||options.any((x)=>x is! String||x.trim().isEmpty||x.length>500)||
        options.map((x)=>_text(x).toLowerCase()).toSet().length!=4||correct is! int||correct<0||correct>=4){
      throw const FormatException('Enter a course, topic, source, permission, question, four distinct answers, correct option and explanation.');
    }
    return {...raw,'options':options.map((x)=>_text(x)).toList()};
  }

  static Map<String,dynamic> score(List<Map<String,dynamic>> questions,Map<String,int> answers, String id,DateTime now,{Map<String,String> working=const {}}){
    if(questions.isEmpty||questions.length>40||id.isEmpty)throw ArgumentError('Choose 1–40 questions.');
    final ids=<String>{};final results=<Map<String,dynamic>>[];
    for(final raw in questions){
      final q=validateQuestion(raw);final qid=q['id'].toString();
      if(!ids.add(qid))throw ArgumentError('Duplicate question.');
      final chosen=answers[qid];if(chosen!=null&&(chosen<0||chosen>=4))throw ArgumentError('Invalid answer.');
      results.add({'question_id':qid,'topic':q['topic'],'course_id':q['course_id'],'course_name':q['course_name'],'course_code':q['course_code'],
        'question':q['question'],'options':q['options'],'chosen_index':chosen,'correct_index':q['correct_index'],
        'correct':chosen==q['correct_index'],if(working[qid]!=null&&working[qid]!.trim().isNotEmpty&&working[qid]!.length<=180&&RegExp(r'^[a-zA-Z0-9_().+*/^% -]+$').hasMatch(working[qid]!))'worked_expression':working[qid]!.trim(),'explanation':q['explanation'],'source':q['source']});
    }
    if(answers.keys.any((id)=>!ids.contains(id))||working.keys.any((id)=>!ids.contains(id)))throw ArgumentError('Answer outside mock.');
    return {'id':id,'created_at':now.toUtc().toIso8601String(),'total':results.length,'correct':results.where((r)=>r['correct']==true).length,'results':results};
  }
}
