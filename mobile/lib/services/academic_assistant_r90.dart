import 'academic_numeric_r211.dart';
import 'logical_route_m50a.dart';
import 'intervention_learning_r101.dart';
import 'academic_insights_r88.dart';
import 'academic_m02_rules.dart';
import 'academic_retention_r99.dart';

/// Pure local coaching. No model, network, institutional or reward decisions.
class AcademicAssistantR90 {
  static String text(Object? value)=>AcademicInsightsR88.text(value);
  static List<Map<String,dynamic>> courses(Map<String,dynamic> memory)=>AcademicM02Rules.maps(memory['courses']);
  static Map<String,dynamic> withFeedback(Map<String,dynamic> memory,Map<String,dynamic> state,DateTime now,int? days,{List<Map<String,dynamic>> attempts=const [],List<Map<String,dynamic>> sessions=const [],List<Map<String,dynamic>> recall=const []}){
    final rows=<Map<String,dynamic>>[];
    for(final c in courses(memory)){
      final id=text(c['course_id']);final minutes=preferred(state,id,now,days),matched=matchedTrials(state,id,attempts,now,days,sessions:sessions,recall:recall),routine=preferredRoutine(state,id,now,days),scored=scoredRoutine(matched); 
      rows.add({...c,'feedback_preferred_minutes':?minutes,'feedback_preferred_routine':?routine,if(matched.isNotEmpty)'matched_trial_results':matched,'scored_preferred_routine':?scored});
    }
    return {...memory,'courses':rows};
  }
  // Keep this small interaction grammar in parity with chat_router_r161.SOCIAL.
  // This only composes ordinary student interaction, never grants access or reads data.
  static final _social=<(RegExp,List<String>)>[
    (RegExp(r"""^(?:hi|hello|hey|good morning|good afternoon|good evening|hi campus ai|hello campus ai)$"""),["Hi! What are you working on today? I can help with your courses, timetable or study priorities.", "Hello! Need help planning study time, reviewing your academic progress or finding a Campus Walk feature?"]),
    (RegExp(r"""^(?:thanks|thank you|thanks campus ai|thank you campus ai|thank you so much)$"""),["You’re welcome. If you have another academic question, just ask.", "Glad to help. We can work through the next study task whenever you’re ready."]),
    (RegExp(r"""^(?:how are you|how are you doing|how is it going)$"""),["I’m ready to help with your studies. How is your academic day going?", "Ready to help! What would make your study day easier?"]),
    (RegExp(r"""^(?:i (?:did (?:bad|badly|poorly) (?:in|on)|failed|did not do well (?:in|on)) (?:my |a |the )?(?:[a-z]{2,6} ?[0-9]{3,4} )?(?:test|exam|quiz)(?: today)?|my (?:test|exam|quiz) went badly(?: today)?)$"""),["That sounds disappointing. One assessment does not establish your overall ability. Which topics caused difficulty, and when is your next assessment? We can use your recorded work to plan revision.", "A difficult assessment can help identify what to work on next. I do not know your score or the questions you missed. Which course and topics should we review?"]),
    (RegExp(r"""^(?:(?:i am|i[’\']m) (?:tired|stressed|overwhelmed|worried) (?:of |about |from |by )?(?:studying|my studies|my exams|my coursework|school)|i need (?:study motivation|academic encouragement))$"""),["Studying can feel demanding. Start with one manageable task and take a short break when needed. What is the most urgent academic task you have today?", "You do not have to tackle all your coursework at once. Choose one recorded deadline or weak topic, and we can work on a realistic next step."]),
  ];
  static String? conversationalText(String question) {
    final q=question.trim().toLowerCase().replaceAll(RegExp(r'\s+'),' ').replaceFirst(RegExp(r'[?!.,]+$'),'').trim();
    if(q.isEmpty||q.length>300)return null;
    for(final entry in _social){if(entry.$1.hasMatch(q)){final variant=q.runes.fold<int>(0,(a,b)=>a+b)%entry.$2.length;return entry.$2[variant];}}
    return null;
  }

  /// Compose a bounded device-local record view. Inputs are already scoped by
  /// the caller; the count describes displayed records, not the total universe.
  static String composeRecords(String question,String label,List<String> rows,{required bool more,String? nextStep}) {
    final shown=rows.take(20).toList();
    if(shown.isEmpty)return 'No $label records are available on this device. Check the relevant feature before drawing conclusions.';
    final noun='$label${shown.length==1?'':'s'}';
    final variant=question.toLowerCase().runes.fold<int>(0,(a,b)=>a+b)%2;
    final intro=variant==0?'Your device has these ${shown.length} $noun.':'Here ${shown.length==1?'is':'are'} ${shown.length} $noun from your device-local records.';
    return [intro,...shown,if(more||rows.length>20)'This is a limited view. Open the feature for more records.',if(nextStep!=null&&nextStep.isNotEmpty)nextStep].join('\n');
  }

  static String _label(Map<String,dynamic> c)=>'${text(c['course_code'])} ${text(c['course_name'])}'.trim();
  static String _normal(String s)=>s.toLowerCase().replaceAll(RegExp(r'[^a-z0-9]+'),' ').trim();
  static bool _contains(String query,String name)=>name.isNotEmpty&&' $query '.contains(' $name ');
  static Map<String,dynamic> answer(String question,Map<String,dynamic> memory,{String? selectedCourse,String? previousCourse,String? previousQuestion,Map<String,dynamic> savedPlan=const {},DateTime? now,bool plus=false,int? historyDays=14}) {
    var q=_normal(question);final all=courses(memory);
    Map<String,dynamic> reply(String message,{String route='',String? id})=>{'message':message,'route':route,'course_id':?id,if(route.isNotEmpty&&route!='courses'&&route!='cgpa')'context_question':q};
    if(!LogicalRouteM50A.instructionSafe(question)||previousQuestion!=null&&!LogicalRouteM50A.instructionSafe(previousQuestion))return reply('Unsupported academic instruction. Nothing was changed.');
    if(q.isEmpty||question.length>400)return reply('Ask a short question about your academic progress.');
    final numeric=AcademicNumericR211.answer(question,plus:plus);if(numeric!=null)return reply(AcademicNumericR211.message(numeric));
    final social=conversationalText(question);if(social!=null)return reply(social);
    if(RegExp(r'\b(cgpa|gpa|grade|grades|pass|fail)\b').hasMatch(q))return reply('I cannot infer grades or a pass probability from study activity. Use the CGPA Goal Simulator with your actual grades and credits.',route:'cgpa');
    // Only explicit short follow-ups may inherit an earlier intent. A named
    // course still wins; a deleted prior course must never become all courses.
    final contextual=RegExp(r'^(and|what about|how about|why|when|which ones|tell me more|explain further|more details|what next|repeat|show (?:it|that|them|those) again|again)\b').hasMatch(q);
    if(RegExp(r'\b(?:someone else|another student|other student|my friend s|my classmate s|their records|their grades)\b').hasMatch(q))return reply('I can only review your own current academic records.');
    if(RegExp(r'\b(?:explain|define|derive|solve|calculate)\b').hasMatch(q)&&RegExp(r'\b(?:my|our)\b').hasMatch(q)&&RegExp(r'\b(?:and|also)\b').hasMatch(q))return reply('Do you want a subject explanation or to review your recorded academic activity? Ask one at a time.');
    final matches=all.where((c){final code=_normal(text(c['course_code'])),name=_normal(text(c['course_name']));return _contains(q,code)||_contains(q,code.replaceAll(' ',''))||_contains(q,name);}).toList();
    if(contextual&&matches.isEmpty&&selectedCourse==null&&previousCourse!=null&&!all.any((c)=>text(c['course_id'])==previousCourse))return reply('The earlier course is no longer available. Select a current course and ask again.');
    final prefixes=all.map((c)=>RegExp(r'^[a-z]{2,6}').firstMatch(_normal(text(c['course_code'])))?.group(0)).whereType<String>().toSet();
    final explicitCodes=RegExp(r'\b([a-z]{2,6})\s*(\d{3,4})\b').allMatches(q).where((m)=>contextual||prefixes.contains(m.group(1))).map((m)=>'${m.group(1)}${m.group(2)}').toSet();
    final knownCodes=all.map((c)=>_normal(text(c['course_code'])).replaceAll(' ','')).toSet();
    if(explicitCodes.any((code)=>!knownCodes.contains(code)))return reply('That course code is not in your current records. Select a current course and ask again.');
    if(matches.length>1)return reply('More than one course matched. Select one course and ask again without naming multiple courses.');
    final selected=all.where((c)=>text(c['course_id'])==selectedCourse).toList();
    if(selectedCourse!=null&&selected.length!=1)return reply('The selected course is no longer available. Select a current course.');
    if(matches.isNotEmpty&&selected.isNotEmpty&&matches.single['course_id']!=selected.single['course_id'])return reply('Your question and selected course differ. Choose the intended course first.');
    // Carry only a valid prior course into an explicit follow-up. New questions
    // with a named course or chosen filter always take precedence.
    final followUp=contextual;
    if(contextual&&matches.isEmpty&&selectedCourse==null&&previousCourse==null&&RegExp(r'\b(?:it|that|this|that course|this course)\b').hasMatch(q))return reply('Which current course do you mean? Select a course or name it.');
    final prior=followUp&&previousCourse!=null?all.where((c)=>text(c['course_id'])==previousCourse).toList():<Map<String,dynamic>>[];
    final scoped=matches.isNotEmpty?matches:selected.isNotEmpty?selected:prior.length==1?prior:all;
    if(scoped.isEmpty)return reply('Add your courses and record academic activity first.',route:'courses');
    final bareFollow=RegExp(r'^(and|what about|how about|tell me more|explain further|more details|what about that|why|when|which ones|repeat|repeat that|again|show (?:it|that|them|those) again)$').hasMatch(q);
    if(bareFollow&&matches.isEmpty&&selectedCourse==null&&previousCourse==null)return reply('Which course or earlier academic topic do you mean? Select a current course or name the detail.');
    if(contextual&&previousQuestion!=null&&previousQuestion.length<=400&&(bareFollow||matches.isNotEmpty&&!RegExp(r'\b(exams?|deadlines?|assignments?|tests?|revision|recall|mastery|practice|forecast|progress|study|plan|schedule|priorit(?:y|ies)|focus|grades?|cgpa|weak|review|outlook|momentum)\b').hasMatch(q))) {
      q=_normal(previousQuestion);
    } else if(bareFollow||(contextual&&matches.isEmpty&&RegExp(r'^(and|what about|how about)\b').hasMatch(q)&&!RegExp(r'\b(exams?|deadlines?|assignments?|tests?|revision|recall|mastery|practice|forecast|progress|study|plan|schedule|priorit(?:y|ies)|focus|weak|review|outlook|momentum)\b').hasMatch(q)))return reply('What would you like to know: deadlines, revisions, progress or a study plan?');
    final c=scoped.first;final id=text(c['course_id']);final label=_label(c);
    final variant=question.toLowerCase().runes.fold<int>(0,(a,b)=>a+b)%2;
    final reasons=(c['reasons'] is List?c['reasons'] as List:const []).map(text).where((s)=>s.isNotEmpty&&(historyDays==null||historyDays>=14||!s.contains('preceding week'))).take(4).join('; ');
    final signals=(c['outlook_signals'] is List?c['outlook_signals'] as List:const []).map(text).where((s)=>s.isNotEmpty).take(3).join('; ');
    if(RegExp(r'\b(saved|outlook|schedule|plan)\b').hasMatch(q)&&RegExp(r'\b(saved|scheduled|14 day|two week)\b').hasMatch(q)){
      final at=now??DateTime.now();
      final rows=AcademicM02Rules.maps(savedPlan['days']);
      if(rows.isEmpty)return reply('No saved outlook is available. Generate one in Autopilot.',route:'autopilot',id:scoped.length==1?id:null);
      if(rows.first['date']!=AcademicM02Rules.day(at))return reply('Your saved outlook is from an earlier day. Refresh it in Autopilot before following its times.',route:'autopilot',id:scoped.length==1?id:null);
      final ids=all.map((c)=>text(c['course_id'])).toSet();
      final today=AcademicM02Rules.maps(rows.first['blocks']).where((b){final course=text(b['course_id']);return (course.isEmpty||ids.contains(course))&&(scoped.length!=1||course==id);}).toList();
      return reply('Saved advisory outlook: ${today.length} suggested blocks today${scoped.length==1?' for $label':''}. Verify current deadlines and completion in Autopilot; a saved suggestion is not recorded work.',route:'autopilot',id:scoped.length==1?id:null);
    }
    if(RegExp(r'\b(exam rescue|rescue plan)\b').hasMatch(q))return reply('Open Exam Rescue to enter the recorded exam and topics, then review a feasible rescue plan.',route:'rescue');
    if(RegExp(r'\b(catch up|catchup|missed blocks)\b').hasMatch(q))return reply('Open Catch-Up to review the remaining exam work without discarding completed blocks.',route:'catch_up');
    if(RegExp(r'\b(tomorrow plan|plan tomorrow|study tomorrow)\b').hasMatch(q))return reply('Review tomorrow’s study blocks around your timetable before saving.',route:'tomorrow',id:scoped.length==1?id:null);
    if(RegExp(r'\b(exam|exams|deadline|deadlines|assignment|assignments|test|tests|due date)\b').hasMatch(q)){
      final deadlines=scoped.where((r)=>DateTime.tryParse(text(r['nearest_deadline']))!=null).toList()..sort((a,b)=>DateTime.parse(text(a['nearest_deadline'])).compareTo(DateTime.parse(text(b['nearest_deadline']))));
      if(deadlines.isEmpty)return reply('No upcoming deadline is recorded for ${scoped.length==1?label:'your current courses'}. Add or verify the date in Study Planner.',route:'planner',id:scoped.length==1?id:null);
      final nearest=deadlines.first;final when=DateTime.parse(text(nearest['nearest_deadline'])).toLocal();
      return reply('${variant==0?'Nearest recorded deadline:':'The next deadline in your records is'} ${_label(nearest)}, ${AcademicM02Rules.day(when)}. ${nearest['next_action']}. Check the recorded date before planning.',route:'planner',id:text(nearest['course_id']));
    }
    if(RegExp(r'\b(weak|weakness|weaknesses|mistake|mistakes|recall|revision|revise|mastery|practice|review)\b').hasMatch(q)){
      final topics=AcademicM02Rules.maps(memory['topics']).where((r)=>scoped.any((x)=>x['course_id']==r['course_id'])&&r['weak']==true).toList();
      final names=topics.take(5).map((r)=>text(r['topic'])).join(', ');
      return reply(topics.isEmpty?'No unresolved weak topic is recorded in this insight window. That is not proof of mastery. Try a practice session.':'Recorded weak topics (${topics.length}): $names. Work through mistakes and scheduled reviews; recall ratings are self-reported.',route:'mastery',id:scoped.length==1?id:null);
    }
    if(RegExp(r'\b(forecast|prediction|predict|outlook|momentum)\b').hasMatch(q)){
      if(scoped.length!=1)return reply('Select one course to inspect its recorded activity outlook.',route:'mastery');
      return reply('$label: ${c['activity_forecast_explanation']??'Forecast unavailable; use recorded activity only.'} Next step: ${c['next_action']}.',route:'mastery',id:id);
    }
    if(RegExp(r'\b(why|risk|behind|progress|performance|improve|outlook|momentum|struggling|falling|doing)\b').hasMatch(q))return reply('${variant==0?'Your recorded activity for $label:':'Here is what your records show for $label:'} ${c['status']}. ${c['weekly_minutes']} recorded minutes in the last 7 days versus ${c['prior_week_minutes']} in the preceding 7 days. ${c['evidence_confidence']}. ${[reasons,signals].where((s)=>s.isNotEmpty).join(" ")} Next step: ${c['next_action']}. These are preparation signals, not grades.',route:'mastery',id:id);
    if(RegExp(r'\b(study|plan|schedule|tonight|today|tomorrow|priority|priorities|focus|start|next)\b').hasMatch(q))return reply('Start with $label: ${c['next_action']}. ${reasons.isEmpty?'Based on your current recorded course priorities.':reasons}. ${c['feedback_preferred_minutes'] is int?'Your repeated feedback suggests ${c['feedback_preferred_minutes']} minute blocks.':c['preferred_minutes'] is int?'Observed session length suggests ${c['preferred_minutes']} minute blocks.':''} ${c['scored_preferred_routine'] is String?'Try ${routineLabel(c['scored_preferred_routine'] as String)} again: repeated non-overlapping matched trials improved; verify with new questions. ':''}${c['feedback_preferred_routine'] is String?'Your completed trials favor ${routineLabel(c['feedback_preferred_routine'] as String)}; this is descriptive.':''} Open Autopilot to check actual available time and generate a plan.',route:'autopilot',id:id);
    return reply('I can answer about recorded deadlines, study priorities, weak topics, progress and CGPA planning. I cannot reliably explain arbitrary course content offline. Ask one of those questions or use the optional excerpt tool if enabled.');
  }

  static bool recoveryReport(String q)=>RegExp(r"(?:i (?:did (?:bad|badly|poorly) (?:in|on)|failed|did not do well (?:in|on)) (?:my |a |the )?(?:[a-z]{2,8} ?[0-9]{3,4}[a-z]? )?(?:test|exam|quiz)(?: today)?|my (?:test|exam|quiz) went badly(?: today)?)",caseSensitive:false).stringMatch(q.trim().replaceFirst(RegExp(r'[?.!]+$'),''))==q.trim().replaceFirst(RegExp(r'[?.!]+$'),'');
  static bool recoveryRequest(String q){final t=q.trim().replaceAll(RegExp(r'\s+'),' ').replaceFirst(RegExp(r'[?.!]+$'),'');return recoveryReport(t)||RegExp(r"^(?:(?:please )?(?:review|show|check|assess) my academic (?:recovery|risks?|weaknesses)(?: (?:for|in) (?:course )?[a-z]{2,8} ?[0-9]{3,4}[a-z]?)?|(?:i am|i[’']m) falling behind)$",caseSensitive:false).hasMatch(t);}
  static String recoveryReview(String q,Map<String,dynamic> memory,Map<String,Map<String,int>> comparisons,DateTime now,int window){
    final rows=courses(memory);final asOf=DateTime.tryParse(text(memory['as_of']));
    if(asOf==null||asOf.isAfter(now)||now.difference(asOf)>const Duration(minutes:5))return 'Academic evidence is unavailable or stale. Refresh your local records. Nothing was changed.';
    if(rows.isEmpty)return 'No current course evidence. Tell me the course title, difficult topic and next assessment date; materials are optional. No grade or weakness has been inferred.';
    final report=recoveryReport(q);final lines=<String>[if(report)'I’m sorry the assessment was difficult. Your report is not a recorded grade.', 'Recovery review as of ${AcademicM02Rules.day(now)} · recorded learning evidence in the last $window days.'];
    for(final c in rows.take(3)){
      final id=text(c['course_id']);final label=_label(c);final weak=AcademicM02Rules.maps(memory['topics']).where((r)=>r['course_id']==id&&r['weak']==true).take(3).map((r)=>text(r['topic'])).where((t)=>t.isNotEmpty).toList();
      final why=(c['reasons'] is List?c['reasons'] as List:const []).map(text).where((s)=>s.isNotEmpty&&(window>=14||!s.contains('preceding week'))).take(4).toList();
      final pairs=comparisons[id];final n=pairs?['pairs']??0,before=pairs?['earlier_correct']??0,after=pairs?['recent_correct']??0;
      final decline=n>=3&&before-after>=2;final priority=c['priority'] is int?c['priority'] as int:0;
      final minutes=c['feedback_preferred_minutes'];final duration=minutes is int&&{15,25,40}.contains(minutes)?minutes:25;
      lines.add('$label — ${priority>=90?'Urgent recorded deadline':weak.isNotEmpty||decline?'Revision attention':'Preparation review'}.');
      if(why.isNotEmpty)lines.add(why.join('; '));
      final supported=c['scored_prerequisite_topics'];if(supported is List&&supported.isNotEmpty)lines.add('Student-confirmed prerequisite relationship with at least three distinct scored questions and at least two latest incorrect responses in the source topic: ${supported.take(3).join(', ')}. Review the foundation; this does not establish the cause of difficulty.');
      if(weak.isNotEmpty)lines.add('Recorded topics needing review: ${weak.join(', ')}. Recall ratings are self-reported.');
      if(n>=3) {
        lines.add('Matched practice question IDs: $before/$n correct in the earlier week and $after/$n in the recent week. ${decline?'Recorded repeat-question performance declined. ':''}Question identity is based on recorded IDs, not independent verification of revisions. Not official grades or general mastery.');
      } else {
        lines.add('Insufficient comparable scored questions to establish a performance trend.');
      }
      final delayed=pairs?['delayed_repeat_miss']??0;if(delayed>0)lines.add('$delayed previously correct questions were answered incorrectly at least one day later, with matching recorded question and options. Retention difficulty is possible; cause is unknown.');final repeated=pairs?['repeat_miss']??0;
      if(repeated>0){lines.add('$repeated matched questions were incorrect in both observation windows. This is a repeat-question signal, not proof of a misconception.');final arithmetic=pairs?['arithmetic_value']??0,units=pairs?['unit_option']??0,conversion=pairs?['conversion_value']??0,formula=pairs?['formula_option']??0,expression=pairs?['recorded_expression']??0,evaluation=pairs?['recorded_evaluation']??0;if(arithmetic+units+conversion+formula+expression+evaluation>0) {
        lines.add('Independently checked recurring selected-option discrepancies: arithmetic value $arithmetic, target unit $units, conversion value $conversion, non-equivalent formula option $formula, different recorded expression $expression, recorded expression/value mismatch $evaluation. Optional working is self-reported; prerequisite gaps and causes remain unknown.');
      } else {
        lines.add('Working or independently verifiable numeric options are missing; the cause of the mistakes is unknown.');
      }}
      final scored=c['scored_preferred_routine'];if(scored is String)lines.add('Try ${routineLabel(scored)} again based on repeated non-overlapping matched trials; not a causal finding.');final trialResults=AcademicM02Rules.maps(c['matched_trial_results']);if(trialResults.isNotEmpty){final t=trialResults.first;lines.add('Completed ${routineLabel(t['routine'] as String)} trial: ${t['earlier_correct']}/${t['pairs']} matched questions correct before and ${t['recent_correct']}/${t['pairs']} after. Observational only; check on new questions before choosing a routine.');}
      if(n>=3&&after-before>=2)lines.add('More matched questions were answered correctly recently. Check with new equivalent scored questions before increasing difficulty; repetition, changed practice and other factors may explain the difference.');
      if(n>=3&&decline)lines.add('Try a short worked example followed by a new scored practice question and delayed Smart Recall. This is a review suggestion, not evidence that the routine will improve grades.');
      if(weak.isEmpty&&why.isEmpty&&!decline)lines.add('No current difficulty signal in this limited record view; this does not establish readiness.');
      lines.add(priority>=90?'First check the recorded deadline in Study Planner; review a feasible Catch-Up or Exam Rescue plan.':weak.isNotEmpty||decline?'Review the named topic in Smart Notes, spend $duration minutes in Quick Study, then use Smart Recall or practice to check understanding.':'Start with a short Quick Study or Smart Recall check; record the topic you find difficult.');
    }
    if(rows.length>3)lines.add('Showing three priority courses; ask about a specific course for a narrower review.');
    lines.add('When is your next assessment, which topic was difficult, and how much time can you study today? Review Daily Missions or Catch-Up before saving any change. Nothing was changed.');
    return lines.join('\n');
  }
  /// Bounded explicit intervention history, no automatic progress or rewards.
  static List<Map<String,dynamic>> history(Map<String,dynamic> state,DateTime now,int? days){
    final cutoff=now.subtract(Duration(days:(days??90).clamp(1,90).toInt()));
    return InterventionLearningR101.unique(AcademicM02Rules.maps(state['entries'])).where((r)=>AcademicInsightsR88.observed(r['created_at'],now,cutoff)!=null).where((r){
      return InterventionLearningR101.routines.contains(InterventionLearningR101.routine(r))&&text(r['course_id']).isNotEmpty&&r['minutes'] is int&&{15,25,40}.contains(r['minutes'])&&{'pending','helpful','not_helpful','skipped'}.contains(r['status']);
    }).toList()..sort((a,b)=>text(b['created_at']).compareTo(text(a['created_at'])));
  }
  static int observedMinutes(List<Map<String,dynamic>> sessions,String course,DateTime start,DateTime end){
    if(!end.isAfter(start))return 0;
    return AcademicInsightsR88.minutes(AcademicInsightsR88.timed(sessions,end,start).where((r)=>text(r['course_id'])==course&&DateTime.parse(text(r['finished_at'])).isAfter(start)).toList());
  }
  static String routineLabel(String kind)=>kind=='retrieval'?'Active recall':kind=='practice'?'Scored question practice':'Timed study';
  static int actions(String kind,String course,List<Map<String,dynamic>> recall,List<Map<String,dynamic>> attempts,DateTime start,DateTime end){
    if(!end.isAfter(start))return 0;
    if(kind=='retrieval')return AcademicInsightsR88.distinct(recall,'created_at',end,start,strictIdentity:true).where((r)=>r['course_id']==course&&r['deleted']!=true&&r['is_deleted']!=true&&r['is_deleted']!=1&&r['archived']!=true&&{'Again','Hard','Good','Easy'}.contains(r['rating'])&&DateTime.parse(text(r['created_at'])).isAfter(start)).length;
    if(kind=='practice')return AcademicRetentionR99.observations(attempts,end,cutoff:start).where((r)=>r['course_id']==course&&(r['observed'] as DateTime).isAfter(start)).length;
    return 0;
  }
  static Map<String,dynamic> begin(Map<String,dynamic> state,String course,int minutes,List<Map<String,dynamic>> sessions,DateTime now,int? days,String id,{String routine='duration',List<Map<String,dynamic>> recall=const [],List<Map<String,dynamic>> attempts=const []}){
    if(course.isEmpty||id.isEmpty||!{15,25,40}.contains(minutes)||!InterventionLearningR101.routines.contains(routine))throw StateError('Choose a current course and study routine.');
    final rows=history(state,now,null);
    if(rows.any((r)=>r['id']==id||r['course_id']==course&&r['status']=='pending'))throw StateError('Review or skip the existing intervention first.');
    if(rows.where((r)=>r['status']=='pending').length>=10)throw StateError('Review an existing intervention first.');
    // Fixed equal windows fit the existing 14-day Free observation allowance.
    final span=(days??7).clamp(1,7).toInt(),start=now.subtract(Duration(days:(days??7).clamp(1,7).toInt()));
    final baseline=observedMinutes(sessions,course,start,now),baselineActions=actions(routine,course,recall,attempts,start,now);
    if(baselineActions>10000)throw StateError('Too many action observations for a bounded trial.');
    return {'entries':[{'id':id,'course_id':course,'minutes':minutes,'created_at':now.toUtc().toIso8601String(),'status':'pending','baseline_minutes':baseline,'baseline_days':span,if(routine!='duration')'routine':routine,if(routine!='duration')'baseline_actions':baselineActions},...rows.where((r)=>r['status']=='pending'),...rows.where((r)=>r['status']!='pending').take(89)].toList()};
  }
  static Map<String,dynamic> outcome(Map<String,dynamic> row,List<Map<String,dynamic>> sessions,DateTime now,{List<Map<String,dynamic>> recall=const [],List<Map<String,dynamic>> attempts=const []}){
    final start=DateTime.tryParse(text(row['created_at']));if(start==null||start.isAfter(now))return {'minutes':0,'complete':false,'actions':0};
    final days=row['baseline_days'];if(days is! int||days<1||days>7)return {'minutes':0,'complete':false,'actions':0};
    final end=start.add(Duration(days:days));final until=now.isBefore(end)?now:end;
    return {'minutes':observedMinutes(sessions,text(row['course_id']),start,until),'complete':!now.isBefore(end),'actions':actions(InterventionLearningR101.routine(row),text(row['course_id']),recall,attempts,start,until)};
  }
  static Map<String,dynamic> feedback(Map<String,dynamic> state,String id,String status,List<Map<String,dynamic>> sessions,DateTime now,int? days,{List<Map<String,dynamic>> recall=const [],List<Map<String,dynamic>> attempts=const []}){
    if(!{'helpful','not_helpful','skipped'}.contains(status))throw StateError('Invalid feedback.');
    final rows=history(state,now,null);final found=rows.where((r)=>r['id']==id&&(r['status']=='pending'||({'helpful','not_helpful'}.contains(r['status'])&&r['observation_complete']==false))).toList();
    if(found.length!=1)throw StateError('This intervention has already changed.');
    final row=found.single;final visible=history(state,now,days).any((r)=>r['id']==id);
    final evidence=visible?outcome(row,sessions,now,recall:recall,attempts:attempts):{'minutes':0,'complete':false,'actions':0};
    if(row['status']!='pending'&&evidence['complete']!=true)throw StateError('Wait until the observation window ends before confirming feedback.');
    final routine=InterventionLearningR101.routine(row);
    if(status!='skipped'&&(!visible||(evidence['minutes'] as int)<1))throw StateError('Record a timed study session after accepting this suggestion, or skip it.');
    if(status!='skipped'&&routine!='duration'&&(evidence['complete']!=true||(evidence['actions'] as int)<1))throw StateError('Complete the observation window with actual recall or scored practice evidence.');
    if((evidence['actions'] as int)>10000)throw StateError('Too many action observations for a bounded trial.');
    if(status=='helpful'&&routine=='duration'){
      final start=DateTime.parse(text(row['created_at']));final end=start.add(Duration(days:row['baseline_days'] as int));final until=now.isBefore(end)?now:end;final target=row['minutes'] as int;
      final match=AcademicInsightsR88.timed(sessions,until,start).any((r)=>text(r['course_id'])==row['course_id']&&DateTime.parse(text(r['finished_at'])).isAfter(start)&&(r['timed_minutes'] as int)>=target-5&&(r['timed_minutes'] as int)<=target+10);
      if(!match)throw StateError('Record a session close to the trial duration before marking it helpful.');
    }
    return {'entries':[for(final r in rows) if(r['id']==id) {...r,'status':status,'feedback_at':now.toUtc().toIso8601String(),'observed_minutes':evidence['minutes'],'observation_complete':evidence['complete'],if(routine!='duration')'observed_actions':evidence['actions']} else r]};
  }
  static Map<String,dynamic> discardTrial(Map<String,dynamic> state,String id,DateTime now,int? days){
    final visible=history(state,now,days);if(visible.where((r)=>r['id']==id).length!=1)throw StateError('Trial changed or is unavailable.');
    final rows=state['entries'];if(rows is! List||rows.where((r)=>r is Map&&r['id']==id).length!=1)throw StateError('Trial identity changed.');return {...state,'entries':rows.where((r)=>r is! Map||r['id']!=id).toList()};
  }
  /// Exact-content, equal-window comparisons of completed non-overlapping trials.
  /// The recorded routine is not a randomized intervention; report changes only.
  static List<Map<String,dynamic>> matchedTrials(Map<String,dynamic> state,String course,List<Map<String,dynamic>> attempts,DateTime now,int? days,{List<Map<String,dynamic>>? sessions,List<Map<String,dynamic>> recall=const []}){
    final rows=history(state,now,days).where((r)=>r['course_id']==course).toList();final out=<Map<String,dynamic>>[];
    ({DateTime start,DateTime end,int span})? window(Map row){final start=DateTime.tryParse(text(row['created_at'])),span=row['baseline_days'];if(start==null||span is! int||span<1||span>7)return null;return (start:start.subtract(Duration(days:span)),end:start.add(Duration(days:span)),span:span);}
    for(final r in rows){final w=window(r),feedback=DateTime.tryParse(text(r['feedback_at']));if(w==null||feedback==null||r['observation_complete']!=true||!{'helpful','not_helpful'}.contains(r['status'])||w.end.isAfter(now)||feedback.isBefore(w.end)||feedback.isAfter(now)||days!=null&&w.start.isBefore(now.subtract(Duration(days:days))))continue;
      if(rows.any((other){if(other['id']==r['id']||other['status']=='skipped')return false;final x=window(other);return x!=null&&x.start.isBefore(w.end)&&w.start.isBefore(x.end);}))continue;
      if(sessions!=null){final start=DateTime.parse(text(r['created_at']));if(observedMinutes(sessions,course,start,w.end)<1)continue;final kind=InterventionLearningR101.routine(r);if(kind!='duration'&&actions(kind,course,recall,attempts,start,w.end)<1)continue;}final pairs=AcademicInsightsR88.recoveryComparisons(attempts,{course},w.end,2*w.span,windowDays:w.span,requireQuestionContent:true)[course];if(pairs==null||(pairs['pairs']??0)<3)continue;
      out.add({'id':r['id'],'routine':InterventionLearningR101.routine(r),'pairs':pairs['pairs'],'earlier_correct':pairs['earlier_correct'],'recent_correct':pairs['recent_correct']});if(out.length>=10)break;
    }return out;
  }
  static String? scoredRoutine(List<Map<String,dynamic>> rows){final groups=<String,List<double>>{};for(final r in rows){final routine=r['routine'],pairs=r['pairs'],before=r['earlier_correct'],after=r['recent_correct'];if(routine is! String||!InterventionLearningR101.routines.contains(routine)||pairs is! int||pairs<3||before is! int||after is! int)continue;(groups[routine]??=<double>[]).add((after-before)/pairs);}final candidates=groups.entries.where((r)=>r.value.length>=2&&r.value.every((x)=>x>0)).map((r)=>(routine:r.key,score:r.value.reduce((a,b)=>a+b)/r.value.length)).toList()..sort((a,b)=>b.score.compareTo(a.score));return candidates.isNotEmpty&&(candidates.length==1||candidates[0].score-candidates[1].score>=.1)?candidates.first.routine:null;}
  static Map<String,dynamic>? completedEvidence(Map<String,dynamic> state,String course,DateTime now,int? days)=>InterventionLearningR101.summarize(history(state,now,days),course,now);
  static String? preferredRoutine(Map<String,dynamic> state,String course,DateTime now,int? days){final value=completedEvidence(state,course,now,days)?['preferred_routine'];return value is String?value:null;}
  /// Early feedback is only an explicit preference, not an effect estimate.
  /// It cannot override completed negative or insufficient comparative evidence.
  static int? preferred(Map<String,dynamic> state,String course,DateTime now,int? days){
    final validated=completedEvidence(state,course,now,days)?['preferred_minutes'];if(validated is int)return validated;
    final rows=history(state,now,days).where((r)=>r['course_id']==course&&InterventionLearningR101.routine(r)=='duration'&&{'helpful','not_helpful'}.contains(r['status'])&&r['observed_minutes'] is int&&(r['observed_minutes'] as int)>0&&AcademicInsightsR88.observed(r['feedback_at'],now,DateTime.parse(text(r['created_at'])))!=null).toList();
    if(rows.any((r)=>r['observation_complete']==true||r['status']=='not_helpful'))return null;
    rows.sort((a,b)=>DateTime.parse(text(a['created_at'])).compareTo(DateTime.parse(text(b['created_at']))));
    final counts=<int,int>{};DateTime? end;
    for(final r in rows){final start=DateTime.parse(text(r['created_at'])),feedback=DateTime.parse(text(r['feedback_at']));if(!feedback.isAfter(start)||(end!=null&&start.isBefore(end)))continue;end=feedback;final m=r['minutes'] as int;counts[m]=(counts[m]??0)+1;}
    final valid=counts.keys.where((m)=>counts[m]!>=2).toList()..sort((a,b){final p=counts[b]!.compareTo(counts[a]!);return p==0?a.compareTo(b):p;});
    return valid.isEmpty?null:valid.first;
  }
  static void enrich(List<Map<String,dynamic>> candidates,Map<String,dynamic> state,DateTime now,int? days,{List<Map<String,dynamic>> attempts=const [],List<Map<String,dynamic>> sessions=const [],List<Map<String,dynamic>> recall=const []}){
    final prefs=<String,int?>{},methods=<String,String?>{},scoredMethods=<String,String?>{};
    for(final row in candidates){if(!{'study','note','recall','due','m02_review'}.contains(row['kind']))continue;final course=text(row['course_id']);if(course.isEmpty)continue;final m=prefs.putIfAbsent(course,()=>preferred(state,course,now,days));if(m!=null){row['preferred_minutes']=m;row['coaching_reason']='${row['coaching_reason']??'Study priority'} · Preferred session length from your recorded feedback';}final method=methods.putIfAbsent(course,()=>preferredRoutine(state,course,now,days));if(method!=null)row['coaching_reason']='${row['coaching_reason']??'Study priority'} · ${routineLabel(method)} was helpful in completed trials (advisory)';final scored=scoredMethods.putIfAbsent(course,()=>scoredRoutine(matchedTrials(state,course,attempts,now,days,sessions:sessions,recall:recall)));if(scored!=null)row['coaching_reason']='${row['coaching_reason']??'Study priority'} · Try ${routineLabel(scored)} again; repeated matched scores improved, not causal';}
  }
}
