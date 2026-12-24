import 'dart:math' as math;
import 'dart:convert';

/// Descriptive within-student comparisons of complete, non-overlapping trials.
/// Activity and self-reported helpfulness do not establish causal learning gains.
class InterventionLearningR101 {
  static const routines={'duration','retrieval','practice'};
  static String routine(Map row)=>!row.containsKey('routine')?'duration':row['routine'] is String?row['routine'] as String:'invalid';
  static Object? _canonical(Object? x){if(x is Map){final keys=x.keys.whereType<String>().toList()..sort();return {for(final k in keys)k:_canonical(x[k])};}if(x is List)return x.map(_canonical).toList();return x;}
  static List<Map<String,dynamic>> unique(List<Map<String,dynamic>> rows){
    final byId=<String,Map<String,dynamic>>{},signatures=<String,String>{},bad=<String>{};
    for(final r in rows){final id=r['id'];if(id is! String||id.trim().isEmpty)continue;final value=jsonEncode(_canonical(r));if(signatures.containsKey(id)&&signatures[id]!=value)bad.add(id);signatures[id]=value;byId[id]=r;}
    return byId.entries.where((e)=>!bad.contains(e.key)).map((e)=>e.value).toList();
  }
  static Map<String,dynamic>? summarize(List<Map<String,dynamic>> history,String course,DateTime now){
    final rows=unique(history).where((r)=>r['course_id']==course&&r['observation_complete']==true&&{'helpful','not_helpful'}.contains(r['status'])).toList()
      ..sort((a,b){final at=DateTime.tryParse('${a['created_at']}'),bt=DateTime.tryParse('${b['created_at']}');if(at==null)return bt==null?0:-1;return bt==null?1:at.compareTo(bt);});
    final scores=<String,List<int>>{},deltas=<String,List<double>>{},actionDeltas=<String,List<double>>{};
    final lengths=<String,int>{},kinds=<String,String>{};DateTime? lastEnd;
    for(final r in rows){
      final start=DateTime.tryParse('${r['created_at']}'),feedback=DateTime.tryParse('${r['feedback_at']}');
      final m=r['minutes'],days=r['baseline_days'],before=r['baseline_minutes'],after=r['observed_minutes'],kind=routine(r);
      if(!routines.contains(kind)||start==null||feedback==null||m is! int||!{15,25,40}.contains(m)||days is! int||days<1||days>7||before is! int||after is! int||before<0||after<=0||before>1440*days||after>1440*days)continue;
      final a=r['baseline_actions'],b=r['observed_actions'];
      if(kind!='duration'&&(a is! int||b is! int||a<0||b<=0||a>10000||b>10000))continue;
      final end=start.add(Duration(days:days)),baselineStart=start.subtract(Duration(days:days));
      if(end.isAfter(now)||feedback.isBefore(end)||feedback.isAfter(now)||(lastEnd!=null&&baselineStart.isBefore(lastEnd)))continue;
      lastEnd=end;final key=kind=='duration'?'duration:$m':kind;
      lengths[key]=m;kinds[key]=kind;(scores[key]??=[]).add(r['status']=='helpful'?1:0);(deltas[key]??=[]).add((after-before)/days);
      if(kind!='duration')(actionDeltas[key]??=[]).add(((b as int)-(a as int))/days);
    }
    double median(List<double> values){values.sort();return values.length.isOdd?values[values.length~/2]:(values[values.length~/2-1]+values[values.length~/2])/2;}
    final summaries=<Map<String,dynamic>>[];
    for(final entry in scores.entries){
      final n=entry.value.length;if(n<3)continue;final positive=entry.value.reduce((a,b)=>a+b),p=positive/n;
      const z=1.96;final lower=(p+z*z/(2*n)-z*math.sqrt((p*(1-p)+z*z/(4*n))/n))/(1+z*z/n);
      final kind=kinds[entry.key]!;
      summaries.add({'routine':kind,'minutes':lengths[entry.key],'trials':n,'helpful':positive,'lower':lower,'median_daily_change':median(deltas[entry.key]!).round(),if(kind!='duration')'median_daily_action_change':median(actionDeltas[entry.key]!)});
    }
    if(summaries.isEmpty)return null;
    summaries.sort((a,b){final p=(b['lower'] as double).compareTo(a['lower'] as double);if(p!=0)return p;final k=(a['routine'] as String).compareTo(b['routine'] as String);return k!=0?k:(a['minutes'] as int).compareTo(b['minutes'] as int);});
    final lengthsAccepted=summaries.where((r)=>r['routine']=='duration'&&(r['lower'] as double)>=0.5&&(r['median_daily_change'] as int)>=0);
    final routinesAccepted=summaries.where((r)=>r['routine']!='duration'&&(r['lower'] as double)>=0.5&&(r['median_daily_change'] as int)>=0&&(r['median_daily_action_change'] as double)>0);
    return {'summaries':summaries,'preferred_minutes':lengthsAccepted.isEmpty?null:lengthsAccepted.first['minutes'],'preferred_routine':routinesAccepted.isEmpty?null:routinesAccepted.first['routine']};
  }
}
