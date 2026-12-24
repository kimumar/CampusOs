import 'dart:convert';
import 'academic_m02_rules.dart';
import 'academic_revision_cache_r98.dart';

/// Course-local scored repeat-question evidence; never predicts grades or
/// mastery. The curve is a descriptive empirical estimate of repeat correctness.
class AcademicRetentionR99 {
  static int bucket(int days)=>days<=1?0:days<=3?1:days<=7?2:3;
  static bool _deleted(Map row)=>row['deleted']==true||row['is_deleted']==true||row['is_deleted']==1||row['archived']==true;
  static String identity(Map row)=>jsonEncode([row['course_id'],row['question_id']]);
  static Object? _canonical(Object? x){
    if(x is Map){final keys=x.keys.whereType<String>().toList()..sort();return {for(final k in keys) k:_canonical(x[k])};}
    if(x is List)return x.map(_canonical).toList();return x;
  }
  /// Old attempts without an attempt ID are accepted by observation identity,
  /// but cannot manufacture repeat evidence at the same timestamp. Conflicting
  /// identified attempts and contradictory same-time question scores are excluded.
  static List<Map<String,dynamic>> observations(List<Map<String,dynamic>> attempts,DateTime now,{DateTime? cutoff,bool forRevision=false}){
    final ids=<String,String>{},bad=<String>{};
    for(final a in attempts){final id=a['id'];if(id is! String||id.trim().isEmpty)continue;
      final signature=jsonEncode(_canonical(a));final previous=ids[id];if(previous!=null&&previous!=signature)bad.add(id);ids[id]=signature;}
    final byKey=<String,Map<String,dynamic>>{},conflicts=<String>{};
    for(final a in attempts){
      final at=DateTime.tryParse('${a['created_at']}');if(at==null||at.isAfter(now)||(cutoff!=null&&at.isBefore(cutoff))||_deleted(a)||bad.contains(a['id']))continue;
      for(final r in AcademicM02Rules.maps(a['results'])){
        final id=r['question_id'],course=r['course_id'];
        if(id is! String||course is! String||id.trim().isEmpty||course.trim().isEmpty||id!=id.trim()||course!=course.trim()||r['correct'] is! bool||_deleted(r))continue;
        final key=jsonEncode([identity(r),at.toUtc().toIso8601String()]);
        final old=byKey[key];if(old!=null&&old['correct']!=r['correct']){
          conflicts.add(key);
          if(forRevision&&old['correct']==false)continue;
        }
        byKey[key]={...r,'observed':at};
      }
    }
    final out=byKey.entries.where((e)=>forRevision||!conflicts.contains(e.key)).map((e)=>e.value).toList();
    out.sort((a,b){final c=(a['observed'] as DateTime).compareTo(b['observed'] as DateTime);return c!=0?c:identity(a).compareTo(identity(b));});
    return out;
  }
  static Map<String,dynamic> fit(List<Map<String,dynamic>> attempts,DateTime now,{String? course}){
    final timeState=[for(final a in attempts) _observed(a['created_at'],now)];
    return AcademicRevisionCacheR98.memo('retention-r123',[attempts,timeState,course],
      ()=>fitObservations(observations(attempts,now).where((r)=>course==null||r['course_id']==course).toList()),AcademicRevisionCacheR98.cloneMap);
  }
  static bool _observed(Object? raw,DateTime now){final at=DateTime.tryParse('$raw');return at!=null&&!at.isAfter(now);}
  /// A chronological split at a distinct instant. Use earlier scores only to
  /// estimate four delay bands, pooling adjacent violations of monotonicity.
  static Map<String,dynamic> fitObservations(List<Map<String,dynamic>> events){
    final last=<String,DateTime>{},rows=<Map<String,dynamic>>[];
    for(final e in events){final key=identity(e),at=e['observed'] as DateTime,prior=last[key];
      if(prior!=null&&!at.isAfter(prior))continue;last[key]=at;
      if(prior!=null&&at.difference(prior).inHours>=12)rows.add({'key':key,'at':at,'bucket':bucket(at.difference(prior).inDays),'y':e['correct']==true?1:0});}
    final unavailable={'validated':false,'repeat_observations':rows.length,'distinct_questions':events.map(identity).toSet().length,'repeat_distinct_questions':rows.map((r)=>r['key']).toSet().length};
    if(rows.length<40||(unavailable['repeat_distinct_questions'] as int)<5)return {...unavailable,'reason':'insufficient_repeat_evidence'};
    var split=rows.length*3~/4;
    while(split>0&&rows[split-1]['at']==rows[split]['at']) {
      split--;
    }
    if(split<30||rows.length-split<10)return {...unavailable,'reason':'insufficient_separate_validation'};
    final train=rows.take(split),test=rows.skip(split).toList();
    final counts=List<int>.filled(4,0),hits=List<int>.filled(4,0),heldCounts=List<int>.filled(4,0);
    for(final row in train){final b=row['bucket'] as int;counts[b]++;hits[b]+=row['y'] as int;}
    final base=(hits.fold<int>(0,(a,b)=>a+b)+1)/(split+2);
    final supported=[for(var i=0;i<4;i++)if(counts[i]>=5)i];
    if(supported.length<2)return {...unavailable,'reason':'insufficient_delay_variation'};
    final groups=<List<int>>[],sums=<double>[],weights=<double>[];
    for(final b in supported){groups.add([b]);sums.add(hits[b]+2*base);weights.add(counts[b]+2.0);
      while(groups.length>=2&&sums[sums.length-2]/weights[weights.length-2]<sums.last/weights.last){
        final g=groups.removeLast(),s=sums.removeLast(),w=weights.removeLast();groups.last.addAll(g);sums[sums.length-1]+=s;weights[weights.length-1]+=w;}}
    final p=List<double>.filled(4,base);
    for(var i=0;i<groups.length;i++){for(final b in groups[i]) {
      p[b]=sums[i]/weights[i];
    }}
    double score=0,baseline=0,actual=0,predicted=0;
    for(final row in test){final y=row['y'] as int,b=row['bucket'] as int;heldCounts[b]++;final estimate=p[b];score+=(estimate-y)*(estimate-y);baseline+=(base-y)*(base-y);actual+=y;predicted+=estimate;}
    score/=test.length;baseline/=test.length;
    final valid=score+0.005<baseline&&(actual-predicted).abs()/test.length<=0.2&&supported.where((b)=>heldCounts[b]>=2).length>=2;
    return {...unavailable,'validated':valid,'reason':valid?'validated':'holdout_rejected','held_out':test.length,'brier':score,'baseline_brier':baseline,'calibration_error':(actual-predicted).abs()/test.length,'probabilities':p,'training_counts':counts,'held_counts':heldCounts};
  }
  static int interval(Map<String,dynamic> model,int days){
    if(model['validated']!=true||days<=1)return days;
    final probabilities=model['probabilities'] as List<double>,counts=model['training_counts'] as List<int>;
    final held=model['held_counts'];
    bool supported(int b)=>counts[b]>=5&&(held is! List||held[b]>=2);
    // Unsupported intended delay does not justify a personalized change.
    if(!supported(bucket(days)))return days;
    for(var d=days;d>=1;d--){final b=bucket(d);if(supported(b)&&probabilities[b]>=0.7)return d;}
    return 1;
  }
}
