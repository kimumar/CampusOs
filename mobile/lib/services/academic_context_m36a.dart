import '../models/campus_course.dart';
import 'academic_assistant_r90.dart';
import 'academic_insights_r88.dart';
import 'grade_calculator.dart';

/// Stateless projections over existing, already authorized account-local rows.
/// No persistent profile, remote calls, inferred grades or generative prompts.
class AcademicContextM36A {
  static final _code=RegExp(r'\b([a-z]{2,8})\s*(\d{3,4}[a-z]?)\b',caseSensitive:false);
  static String normalize(String s)=>s.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]+'),' ').trim();
  static String compact(String s)=>normalize(s).replaceAll(' ','');
  static bool _contains(String q,String v)=>v.isNotEmpty&&' $q '.contains(' $v ');
  static Set<String> requestedCodes(String question)=>_code.allMatches(question).where((m)=>!{'last','past','next','year','for','since','over','within','after','before','from','about','around','time','total'}.contains(m[1]!.toLowerCase())).map((m)=>'${m[1]}${m[2]}'.toLowerCase()).toSet();
  /// A named but unavailable course must never fall back to the entire library.
  /// Duplicate codes/titles (including different programmes) require selection.
  static ({List<CampusCourse> courses,bool scoped,String? error}) select(String question,List<CampusCourse> available){
    final q=normalize(question),codes=requestedCodes(q);
    final live=available.where((c)=>!c.isDeleted&&c.id.isNotEmpty).toList();
    final named=RegExp(r'\b(?:for|in|about|of)\s+(?:my\s+)?course\s+([^?!.]{1,100})[?!.]?$',caseSensitive:false).firstMatch(question);
    final title=named==null?null:normalize(named[1]!);
    final matches=live.where((c)=>codes.contains(compact(c.code))||(codes.isEmpty&&(title==null?_contains(q,normalize(c.title)):normalize(c.title)==title))).toList();
    if(title!=null&&codes.isEmpty&&matches.isEmpty)return (courses:<CampusCourse>[],scoped:true,error:'That course is not in your current records.');
    if(codes.length>1||matches.length>1)return (courses:<CampusCourse>[],scoped:true,error:'More than one course matches. Name one current course.');
    if(codes.isNotEmpty&&(matches.length!=1||!codes.contains(compact(matches.single.code))))return (courses:<CampusCourse>[],scoped:true,error:'That course is not in your current records. I cannot infer its personal academic data.');
    return (courses:matches.isEmpty?live:matches,scoped:matches.isNotEmpty,error:null);
  }
  static String history(String q,List<Map<String,dynamic>> sessions,Set<String> ids,DateTime now,int? historyDays,{required bool scoped}){
    final days=historyDays==null?7:historyDays.clamp(1,7).toInt();
    final rows=AcademicInsightsR88.timed(sessions,now,now.subtract(Duration(days:days))).where((r)=>ids.contains(r['course_id'])||(!scoped&&(r['course_id']==null||r['course_id']==''))).toList();
    if(rows.isEmpty)return 'No timed study sessions are recorded in this $days-day local view. Missing records are not evidence of no study.';
    return 'Your device records ${AcademicInsightsR88.minutes(rows)} minutes of timed study in the last $days days. This measures recorded activity, not learning or grades.';
  }
  static String preferences(Map<String,dynamic> settings){
    final minutes=settings['minutes'];
    if(minutes is! int||minutes<15||minutes>240)return 'No saved study-time target is available on this device.';
    return 'Your saved study-time target is $minutes minutes. This is a preference, not a completed study session.';
  }
  static String projections(Map<String,dynamic> scenarios,List<CampusCourse> current,{required bool scoped}){
    final ids={for(final c in current)c.id:c};final rows=<String>[];
    for(final v in scenarios.values.take(500)){
      if(v is! Map||v['five_point'] is! bool||v['grades'] is! Map)continue;
      final scale=v['five_point']==true?GradeCalculator.fivePoint:GradeCalculator.fourPoint;
      final grades=v['grades'] as Map;
      if(scoped){for(final id in ids.keys){final grade=grades[id];if(grade is String&&scale.containsKey(grade))rows.add('${ids[id]!.code}: $grade (saved hypothetical grade)');}}
      else {
        // Do not display a projection derived from a deleted or unavailable course.
        if(grades.isEmpty||grades.entries.any((e)=>!ids.containsKey(e.key)||e.value is! String||!scale.containsKey(e.value)))continue;
        final p=v['projection'];if(p is num&&p.isFinite&&p>=0&&p<=(v['five_point']==true?5:4))rows.add('${p.toStringAsFixed(2)} / ${v['five_point']==true?5:4} (saved projection)');
      }
      if(rows.length>=5)break;
    }
    if(rows.isEmpty)return 'No applicable saved grade scenario is available. Campus Walk does not have verified official grades here.';
    return '${rows.take(5).join('\n')}\nThese are hypothetical saved scenarios, not actual grades or a prediction.';
  }
  static String assessments(String q,List<Map<String,dynamic>> tasks,Set<String> ids,{required bool scoped}){
    final wanted=RegExp(r'\b(exams?|tests?|assessments?)\b',caseSensitive:false).hasMatch(q);
    final rows=tasks.where((r)=>r['deleted']!=true&&r['is_deleted']!=true&&r['is_deleted']!=1&&(ids.contains(r['course_id'])||(!scoped&&(r['course_id']==null||r['course_id']=='')))&&(!wanted||{'exam','test'}.contains(r['kind']))&&r['title'] is String&&DateTime.tryParse('${r['due_at']}')!=null).toList();
    return AcademicAssistantR90.composeRecords(q,wanted?'assessment':'task',rows.take(20).map((r)=>'${r['title']} · ${r['due_at']} · ${r['done']==true?'Completed':'Pending'}').toList(),more:rows.length>20);
  }
}
