import 'academic_feature_r162.dart';
import 'dart:convert';
import 'academic_assistant_r90.dart';
import '../services/academic_brain_r89.dart';
import '../services/grade_calculator.dart';
import 'cgpa_simulator_screen.dart';
import '../services/academic_assistant_r90.dart';
import '../services/academic_horizon_r103.dart';
import '../services/academic_change056.dart';
import 'academic_planner_screen.dart';
import 'academic_intelligence_m02.dart';
import 'recall_history_screen.dart';
import 'focus_study_screen.dart';
import '../services/lesson_notes_storage.dart';
import '../services/academic_insights_r88.dart';
import '../services/academic_task_storage.dart';
import 'academic_allowances_m24.dart';
import '../services/academic_notifications.dart';
import '../widgets/remote_feature_gate_r36.dart';
import 'package:flutter/material.dart';
import '../services/academic_autopilot_m02.dart';
import '../services/academic_quota_m24.dart';
import '../services/academic_m02_rules.dart';
import '../services/academic_m02_storage.dart';
import '../services/revision_m02.dart';
import 'institutional_questions_m02.dart';
import '../services/auth_api.dart';
import '../services/course_storage.dart';
import '../services/lecture_storage.dart';
import '../services/recall_storage.dart';
import '../services/study_mission_storage.dart';
import '../services/study_session_storage.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';

/// Private practice and local coaching, never a published question catalogue.
class AcademicCoachM02 extends StatefulWidget {
  const AcademicCoachM02({super.key,this.initialTab=0,this.targetWeakTopics=false,this.initialTomorrow=false,this.initialCourseId,this.confirmAssistantPlan=false,this.initialMinutes=90});
  final String? initialCourseId;
  final bool initialTomorrow;
  final bool confirmAssistantPlan;
  final int initialMinutes;
  final int initialTab;
  final bool targetWeakTopics;
  @override
  State<AcademicCoachM02> createState()=>_AcademicCoachM02State();
}
class _AcademicCoachM02State extends State<AcademicCoachM02> {
  final epoch=AuthApi.sessionGeneration;
  final minutes=TextEditingController(text:'90');
  final goal=TextEditingController(), priorCgpa=TextEditingController(), priorUnits=TextEditingController();
  int goalScale=5;
  bool busy=false,loading=true,tomorrow=false,weakOnly=false,autoOutlook=false;
  int availableStart=420,availableEnd=1320;
  int? commitmentStart,commitmentEnd;
  String assessmentMode='mock';
  String? assessmentOperation;
  List<Map<String,dynamic>> recommendations=[];
  Map<String,dynamic> horizonPreview={}, graphSettings={};
  Map<String,int> horizonOverrides={};
  int tab=0,graphLimit=30;
  String? error,courseFilter;
  Map<String,dynamic> practice={},plan={},latest={},reviewBank={};
  List<Map<String,dynamic>> quiz=[];
  Map<String,int> answers={};
  Map<String,String> working={};
  bool get permitted=>!AuthApi.protectedStudyBlocked&&epoch==AuthApi.sessionGeneration&&AuthApi.hasAcademicIntelligence&&AuthApi.remoteFeatureEnabled('academic_coach');
  List<Map<String,dynamic>> get questions=>AcademicM02Rules.maps(practice['questions']);
  List<Map<String,dynamic>> get attempts=>AcademicM02Rules.maps(practice['attempts']);
  List<Map<String,dynamic>> get mastery=>AcademicM02Rules.maps(_memory()['mastery']);
  @override
  void initState(){super.initState();minutes.text=widget.initialMinutes.clamp(15,240).toString();AcademicHorizonR103.changes.addListener(_onHorizonChanged);tab=widget.initialTab;courseFilter=widget.initialCourseId;weakOnly=widget.targetWeakTopics;tomorrow=widget.initialTomorrow;_load();}
  @override
  void dispose(){AcademicHorizonR103.changes.removeListener(_onHorizonChanged);minutes.dispose();goal.dispose();priorCgpa.dispose();priorUnits.dispose();super.dispose();}
  void _onHorizonChanged(){
    if(!mounted||!permitted||loading||busy)return;
    final saved=AcademicM02Storage.cached(AcademicHorizonR103.record,epoch);
    final overrides=AcademicM02Storage.cached('brain_horizon_settings_r91',epoch);
    setState((){horizonPreview=saved;horizonOverrides=AcademicBrainR89.currentOverrides(overrides['overrides'],DateTime.now());});
  }
  void _check(){if(AuthApi.protectedStudyBlocked)throw StateError('Study assistance unavailable during protected competition.');AcademicM02Storage.requireAccess(epoch);if(!AuthApi.remoteFeatureEnabled('academic_coach'))throw StateError('Feature access changed.');}
  Future<void> _load() async {
    try{_check();await StudyMissionStorage.initialize();await CourseStorage.initialize();await LectureStorage.initialize();await LessonNotesStorage.initialize();await StudySessionStorage.initialize();await RecallStorage.initialize();await AcademicTaskStorage.initialize();
      _check();await StudyMissionStorage.ensureToday();
      final data=await AcademicM02Storage.read('practice',epoch);
      final prefs=await AcademicM02Storage.read('coach_settings',epoch);
      final bank=await AcademicM02Storage.read('bank',epoch);
      final graph=await AcademicM02Storage.read('brain_links',epoch);
      final horizonSettings=await AcademicM02Storage.read('brain_horizon_settings_r91',epoch);
      if(AcademicHorizonR103.permitted(epoch)){try{await AcademicHorizonR103.request(epoch);}catch(_){/* Retain saved advisory plan if refresh fails. */}}
      final savedHorizon=await AcademicM02Storage.read('brain_horizon_plan_r99',epoch);
      _check();if(!mounted)return;
      setState((){practice=data;reviewBank=bank;graphSettings=graph;horizonPreview=savedHorizon;autoOutlook=AcademicHorizonR103.permitted(epoch)&&savedHorizon['auto_settings'] is Map&&savedHorizon['auto_settings']['enabled']==true;horizonOverrides=AcademicBrainR89.currentOverrides(horizonSettings['overrides'],DateTime.now());minutes.text=(widget.confirmAssistantPlan?widget.initialMinutes:(prefs['minutes']??90)).toString();availableStart=prefs['available_start'] is int?prefs['available_start'] as int:420;availableEnd=prefs['available_end'] is int?prefs['available_end'] as int:1320;commitmentStart=prefs['commitment_start'] as int?;commitmentEnd=prefs['commitment_end'] as int?;loading=false;error=null;});
      final saved=await AcademicM02Storage.read('coach_plan',epoch);
      _check();if(mounted)setState(()=>plan=saved);
    }catch(_){if(mounted)setState((){loading=false;error='Unable to load private academic coaching. Reopen or refresh.';});}
  }
  Future<void> _run(Future<void> Function() action)async{
    if(busy)return;setState((){busy=true;error=null;});
    try{await AuthApi.requireProtectedStudyAccess();_check();await action();await AuthApi.requireProtectedStudyAccess();_check();if(mounted)setState((){});}catch(e){if(mounted){setState(()=>error=e.toString());if(e is CampusAuthHttpException&&e.code=='free_quota_exhausted')showAcademicAllowanceNotice(context,e);}}
    finally{if(mounted){setState(()=>busy=false);_onHorizonChanged();}}
  }
  Map<String,dynamic>? _goalRequirement(){
    if([goal.text,priorCgpa.text,priorUnits.text].every((s)=>s.trim().isEmpty))return null;
    if(!AuthApi.remoteFeatureEnabled('cgpa')||!AuthApi.remoteFeatureEnabled('courses'))throw StateError('CGPA goal access changed.');
    final previous=double.tryParse(priorCgpa.text.trim()), target=double.tryParse(goal.text.trim()), units=int.tryParse(priorUnits.text.trim());
    final courses=CourseStorage.getCourses();
    if(previous==null||target==null||units==null||courses.isEmpty||courses.any((c)=>c.units<0||c.units>100)||courses.map((c)=>c.id).toSet().length!=courses.length)throw StateError('Enter the previous CGPA, completed units, target and a complete valid current course load.');
    final result=GradeCalculator.goalRequirement(scale:goalScale,previous:previous,previousUnits:units,currentUnits:courses.fold<int>(0,(n,c)=>n+c.units),target:target);
    if(result==null)throw StateError('Review grading scale, CGPA and credit units.');return result;
  }
  String _goalText(Map<String,dynamic> g)=>g['feasible']==true?'Target arithmetic: approximate required semester average ${(g['required_average'] as double).toStringAsFixed(2)} across ${g['current_units']} registered units. Not a grade prediction.':'Target exceeds this semester’s maximum possible CGPA ${(g['maximum_cgpa'] as double).toStringAsFixed(2)}. Review your target or timeline; no grade is promised.';
  String _planInputs()=>jsonEncode([minutes.text,availableStart,availableEnd,commitmentStart,commitmentEnd,tomorrow,courseFilter,goalScale,goal.text,priorCgpa.text,priorUnits.text,AuthApi.remoteAccessFingerprint,CourseStorage.getCourses().map((c)=>c.toMap()).toList()]);
  Future<void> _preview({String? operation,bool savePreferences=false}) async {
    _check();if(!AuthApi.remoteFeatureEnabled('timetable')||!AuthApi.remoteFeatureEnabled('planner'))throw StateError('Current timetable and planner access are required to check conflicts.');if((commitmentStart==null)!=(commitmentEnd==null)||(commitmentStart!=null&&commitmentStart!>=commitmentEnd!))throw StateError('Choose both commitment times in chronological order.');final n=int.tryParse(minutes.text.trim());if(n==null||n<15||n>240)throw StateError('Enter 15–240 available minutes.');
    if(courseFilter!=null&&!CourseStorage.getCourses().any((c)=>c.id==courseFilter&&!c.isDeleted))throw StateError('Selected course is no longer available.');
    final inputWitness=_planInputs();final goalResult=_goalRequirement();
    final now=DateTime.now();final day=DateTime(now.year,now.month,now.day+(tomorrow?1:0));
    final completed=tomorrow?<String>{}:StudyMissionStorage.today().where((row)=>row['done']==true).map((row)=>row['id'].toString()).toSet();
    final forecast=AcademicAutopilotM02.studyForecast(StudySessionStorage.all(),now,historyDays:AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14),activeCourseIds:CourseStorage.getCourses().map((c)=>c.id).toSet());
    final typical=forecast==null||forecast['recent_active_days']==0?null:(forecast['recent_minutes']!/forecast['recent_active_days']!).round().clamp(15,45).toInt();
    final suggestions=StudyMissionStorage.suggestionsFor(day,advancedPlan:true,max:32,observedAt:now,selectedCourseId:courseFilter).where((row)=>!completed.contains(row['id'].toString())&&(courseFilter==null||row['course_id']==courseFilter)).take(16).map((row)=> <String,dynamic>{...row,if(typical!=null&&row['kind']!='task'&&row['preferred_minutes']==null)'preferred_minutes':typical}).toList();
    // Keep generated plan advice separate from actual completed work. Free
    // students receive the same evidence-based planning within their quota.
    final lectureRows=LectureStorage.getLectures().map((l)=>l.toMap()).toList();
    final next=AcademicAutopilotM02.schedule(suggestions,lectureRows,day,now,n,availableStart:availableStart,availableEnd:availableEnd,commitments:[if(commitmentStart!=null&&commitmentEnd!=null)[commitmentStart!,commitmentEnd!]]);
    if(typical!=null)next['adaptive_block_minutes']=typical;
    if(AcademicM02Rules.maps(next['blocks']).isEmpty) throw StateError('No feasible study blocks. Add academic records or adjust your availability. No plan allowance used.');
    final prior=await AcademicM02Storage.read('coach_plan',epoch);_check();
    {
      if(!mounted)return;
      final approved=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Confirm study plan'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[if(goalResult!=null)Text(_goalText(goalResult)),const Text('Recorded revision signals and course credits inform priorities; missing evidence is not a grade. Review the actual available time.'),if(courseFilter!=null)const Text('This course-specific plan replaces the currently saved coach plan only if you confirm.'),for(final b in AcademicM02Rules.maps(next['blocks'])) Text('${_clock(b['start_minute'] as int)}–${_clock(b['end_minute'] as int)} · ${b['title']}'),for(final b in AcademicM02Rules.maps(next['unscheduled'])) Text('Unscheduled: ${b['title']}')])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Save reviewed plan'))]));
      if(approved!=true||!mounted)return;
      await AuthApi.requireProtectedStudyAccess();_check();
    }
    void validateReview(){
      _check();final checkNow=DateTime.now();
      final currentDone=tomorrow?<String>{}:StudyMissionStorage.today().where((row)=>row['done']==true).map((row)=>row['id'].toString()).toSet();
      final currentForecast=AcademicAutopilotM02.studyForecast(StudySessionStorage.all(),checkNow,historyDays:AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14),activeCourseIds:CourseStorage.getCourses().map((c)=>c.id).toSet());
      final currentTypical=currentForecast==null||currentForecast['recent_active_days']==0?null:(currentForecast['recent_minutes']!/currentForecast['recent_active_days']!).round().clamp(15,45).toInt();
      final currentSuggestions=StudyMissionStorage.suggestionsFor(day,advancedPlan:true,max:32,observedAt:checkNow,selectedCourseId:courseFilter).where((row)=>!currentDone.contains(row['id'].toString())&&(courseFilter==null||row['course_id']==courseFilter)).take(16).map((row)=> <String,dynamic>{...row,if(currentTypical!=null&&row['kind']!='task'&&row['preferred_minutes']==null)'preferred_minutes':currentTypical}).toList();
      if(checkNow.isBefore(now)||checkNow.difference(now).inSeconds>=300||AcademicAutopilotM02.dayKey(checkNow)!=AcademicAutopilotM02.dayKey(now)||!AuthApi.remoteFeatureEnabled('timetable')||!AuthApi.remoteFeatureEnabled('planner')||_planInputs()!=inputWitness||jsonEncode(_goalRequirement())!=jsonEncode(goalResult)||jsonEncode(currentSuggestions)!=jsonEncode(suggestions)||jsonEncode(LectureStorage.getLectures().map((l)=>l.toMap()).toList())!=jsonEncode(lectureRows)||AcademicM02Rules.maps(next['blocks']).any((b)=>!tomorrow&&(b['start_minute'] as int)<=checkNow.hour*60+checkNow.minute))throw StateError('Plan or academic records changed. Review again.');
    }
    validateReview();await AcademicQuotaM24.use(operation ?? (tomorrow?'tomorrow_plan':'autopilot'));
    validateReview();
    if(!await AcademicM02Storage.replaceIfCurrent('coach_plan',prior,next,epoch,allowAbsent:true))throw StateError('Saved plan changed. Review again.');
    if(savePreferences){await AcademicM02Storage.write('coach_settings',{'minutes':n,'available_start':availableStart,'available_end':availableEnd,'commitment_start':commitmentStart,'commitment_end':commitmentEnd},epoch);}
    await AcademicNotifications.reschedule();
    if(mounted)setState(()=>plan=next);
  }
  Future<void> _saveBudget()async{
    final n=int.tryParse(minutes.text.trim());if(n==null||n<15||n>240)throw StateError('Enter 15–240 available minutes.');
    if(mounted)await _preview(savePreferences:true);
  }
  Future<void> _savePractice(Map<String,dynamic> next)async{
    await AcademicM02Storage.write('practice',next,epoch);if(mounted)practice=next;await AcademicChange056.refresh(generation:epoch,syncCloud:false);_check();
  }
  String _clock(int m)=>'${(m~/60).toString().padLeft(2,'0')}:${(m%60).toString().padLeft(2,'0')}';
  Future<void> _pickWindow(bool start,{bool commitment=false})async {
    final value=commitment?(start?commitmentStart??720:commitmentEnd??780):(start?availableStart:availableEnd);
    final picked=await showTimePicker(context:context,initialTime:TimeOfDay(hour:(value~/60)%24,minute:value%60));
    if(picked==null||!mounted||!permitted)return;
    final minute=picked.hour*60+picked.minute;
    setState((){if(commitment){if(start){commitmentStart=minute;}else{commitmentEnd=minute;}}else if(start){availableStart=minute;}else{availableEnd=minute;}});
  }
  Future<void> _openBlock(Map<String,dynamic> b) async {
    _check();final now=DateTime.now();
    if(plan['date']!=AcademicAutopilotM02.dayKey(now))throw StateError('Open study blocks on the planned date or regenerate for today.');
    final id=b['id']?.toString()??'';
    final current=StudyMissionStorage.suggestionsFor(now,advancedPlan:true,max:100).where((r)=>r['id']==id).toList();
    if(current.length!=1||StudyMissionStorage.today().any((r)=>r['id']==id&&r['done']==true))throw StateError('This study priority has changed or is already completed. Regenerate your plan.');
    final row=current.single;final kind=row['kind'];final course=row['course_id']?.toString()??'';
    final feature=switch(kind){'note'=>'smart_notes','recall'||'due'=>'recall','task'=>'planner','m02_review'=>'academic_coach','m02_rescue'||'m02_comeback'=>'exam_rescue',_=>'study'};
    if(!AuthApi.remoteFeatureEnabled(feature))throw StateError('Study material access changed.');
    await AuthApi.requireProtectedStudyAccess();_check();if(!AuthApi.remoteFeatureEnabled(feature)||AuthApi.protectedStudyBlocked)throw StateError('Study material access changed.');
    final deadline=DateTime.tryParse(row['deadline_at']?.toString()??'');
    if({'exam','test'}.contains(row['task_kind'])&&deadline!=null&&!deadline.isAfter(now))throw StateError('The recorded examination has already passed.');
    if(course.isNotEmpty&&!CourseStorage.getCourses().any((c)=>c.id==course))throw StateError('The course is no longer available.');
    if(kind=='m02_review'){setState((){courseFilter=course.isEmpty?null:course;tab=1;});return;}
    Widget destination;
    if(kind=='task'){destination=AcademicPlannerScreen(initialCourseId:course.isEmpty?null:course);}
    else if(kind=='m02_rescue'||kind=='m02_comeback'){destination=AcademicIntelligenceM02(initialSection:kind=='m02_rescue'?0:2);}
    else if(kind=='recall'||kind=='due'){destination=RecallHistoryScreen(initialCourseId:course.isEmpty?null:course);}
    else{
      Map<String,dynamic>? note;
      if(kind=='note'){final matches=LessonNotesStorage.all().where((r)=>r['id']==row['ref_id']&&(r['course_id']??'')==course).toList();if(matches.length!=1)throw StateError('The source note is no longer available.');note=matches.single;}
      destination=FocusStudyScreen(missionId:id,title:row['title']?.toString()??'Study block',courseId:course,initialTopic:note?['title']?.toString()??'',initialNotes:note?['text']?.toString()??'');
    }
    if(!mounted)return;_check();await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>destination));
    if(mounted&&permitted){await AcademicChange056.refresh(generation:epoch,syncCloud:false);await _load();}
  }
  Widget _autopilot()=>StudyPanelM08(title:tomorrow?'Tomorrow’s study plan':'Today’s study plan',icon:Icons.calendar_today_outlined,children:[
    const Text('Suggested blocks fit around your lectures and availability. Plans never change official deadlines or mark tasks complete.'),
    if(courseFilter!=null)TextButton(onPressed:busy?null:()=>setState(()=>courseFilter=null),child:const Text('New daily plan: selected course · Show all courses. The 14-day outlook remains all-course.')),
    Wrap(spacing:8,runSpacing:8,children:[OutlinedButton(onPressed:busy?null:()=>_pickWindow(true),child:Text('From ${_clock(availableStart)}')),OutlinedButton(onPressed:busy?null:()=>_pickWindow(false),child:Text('Until ${_clock(availableEnd)}'))]),
    ExpansionTile(title:const Text('Other commitments'),children:[Wrap(spacing:8,runSpacing:8,children:[TextButton(onPressed:busy?null:()=>_pickWindow(true,commitment:true),child:Text('Busy from ${commitmentStart==null?"—":_clock(commitmentStart!)}')),TextButton(onPressed:busy?null:()=>_pickWindow(false,commitment:true),child:Text('Busy until ${commitmentEnd==null?"—":_clock(commitmentEnd!)}')),TextButton(onPressed:busy?null:()=>setState((){commitmentStart=null;commitmentEnd=null;}),child:const Text('Clear'))])]),
    TextField(controller:minutes,keyboardType:TextInputType.number,decoration:const InputDecoration(labelText:'Remaining available study minutes (15–240)')),
    if(AuthApi.remoteFeatureEnabled('cgpa')&&AuthApi.remoteFeatureEnabled('courses'))ExpansionTile(title:const Text('Optional CGPA target (local estimate)'),children:[
      DropdownButtonFormField<int>(value:goalScale,items:[for(final s in [4,5])DropdownMenuItem(value:s,child:Text('$s-point scale'))],onChanged:busy?null:(s)=>setState(()=>goalScale=s??5)),
      TextField(controller:priorCgpa,enabled:!busy,keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:const InputDecoration(labelText:'Previous CGPA (0 for new student)')),
      TextField(controller:priorUnits,enabled:!busy,keyboardType:TextInputType.number,decoration:const InputDecoration(labelText:'Previously completed credit units')),
      TextField(controller:goal,enabled:!busy,keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:const InputDecoration(labelText:'Target CGPA after this semester')),
      const Text('Uses the current registered credit load. Enter all three fields or leave all blank. Check the course list and grading rules. This cannot establish achievable grades.'),
      TextButton(onPressed:busy?null:()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const CgpaSimulatorScreen())),child:const Text('Open CGPA Goal Simulator'))]),
    SwitchListTile(title:const Text('Plan tomorrow instead'),value:tomorrow,onChanged:busy?null:(v)=>setState(()=>tomorrow=v)),
    FilledButton(onPressed:busy?null:()=>_run(_saveBudget),child:const Text('Generate study plan')),
    if(plan.isNotEmpty) Text('Saved plan date: ${plan["date"] ?? "Unavailable"}'),
    if(plan['adaptive_block_minutes'] is int)Text('Revision block length is adapted to recent timed study activity (up to ${plan["adaptive_block_minutes"]} minutes).'),
    if(plan.isNotEmpty) OutlinedButton.icon(onPressed:busy?null:()=>_run(()=>_preview(operation:'regenerate_plan')),icon:const Icon(Icons.refresh),label:const Text('Regenerate existing plan')),
    OutlinedButton.icon(onPressed:busy?null:()=>_run(()=>_preview(operation:'timetable_optimization')),icon:const Icon(Icons.calendar_view_week),label:const Text('Optimize study around lectures')),
    StudyProgressM08(value:(plan['scheduled_minutes'] as num?)??0,target:((plan['scheduled_minutes'] as num?)??0)+((plan['unused_minutes'] as num?)??0),label:'Planned ${plan['scheduled_minutes']??0} min · unused ${plan['unused_minutes']??0} min'),
    for(final b in AcademicM02Rules.maps(plan['blocks'])) ListTile(onTap:busy?null:()=>_run(()=>_openBlock(b)),trailing:const Icon(Icons.chevron_right),leading:Icon(b['catch_up']==true?Icons.history:Icons.schedule),title:Text(b['title'].toString()),subtitle:Text('${_clock(b['start_minute'] as int)}–${_clock(b['end_minute'] as int)} · ${b['planned_minutes']} min${b['catch_up']==true?' · Catch-up':''}${b['coaching_reason']==null?'':'\n${b['coaching_reason']}'}')),
    if(AcademicM02Rules.maps(plan['blocks']).isEmpty)const StudyNoticeM08(message:'No feasible blocks yet. Add academic records or plan tomorrow.',icon:Icons.event_available),
    for(final b in AcademicM02Rules.maps(plan['unscheduled']))ListTile(title:Text(b['title'].toString()),subtitle:Text(b['unscheduled_reason']?.toString()??'Not scheduled within available time.')),
    _horizonPanel(),
    const Text('Actual progress is recorded in your existing study and recall tools, not by viewing this plan.'),
  ]);
  Future<void> _recommend() async {
    final now=DateTime.now();final days=AcademicQuotaM24.allowance('insight_history_days',14);
    final cutoff=now.subtract(Duration(days:days));
    bool included(Map<String,dynamic> item){final at=DateTime.tryParse('${item['created_at']??''}');return AuthApi.hasUnlimitedAcademicUsage||(at!=null&&!at.isBefore(cutoff)&&!at.isAfter(now));}
    final start=AuthApi.hasUnlimitedAcademicUsage?DateTime.utc(1970):cutoff;
    final ids=CourseStorage.getCourses().map((c)=>c.id).toSet();
    final next=RevisionM02.dueItems(AcademicInsightsR88.distinct(RecallStorage.all().where(included).toList(),'created_at',now,start),AcademicInsightsR88.distinct(RevisionM02.attempts(practice).where(included).toList(),'created_at',now,start),reviewBank,now,includeMaintenance:true).where((r)=>AcademicBrainR89.live(r)&&ids.contains(r['course_id'])&&(courseFilter==null||r['course_id']==courseFilter)).take(20).toList();
    if(next.isEmpty)throw StateError('No review is due in your current insight window. You can still practise or review all saved records.');
    await AcademicQuotaM24.use('revision_recommendations');
    _check(); if(mounted)setState(()=>recommendations=next);
  }
  Map<String,dynamic> _memory(){final now=DateTime.now();final days=AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14);return AcademicAssistantR90.withFeedback(AcademicBrainR89.memory(courses:CourseStorage.getCourses().map((c)=>c.toMap()).toList(),tasks:AcademicTaskStorage.all(),sessions:StudySessionStorage.all(),recall:RecallStorage.all(),attempts:RevisionM02.adaptiveAttempts(practice),bank:reviewBank,now:now,historyDays:days,notes:LessonNotesStorage.all(),questions:questions,links:AcademicM02Rules.maps(graphSettings['links'])),AcademicM02Storage.cached('brain_interventions_r90',epoch),now,days,attempts:RevisionM02.adaptiveAttempts(practice),sessions:StudySessionStorage.all(),recall:RecallStorage.all());}
  Future<void> _editLink({String? suggestedFrom,String? suggestedTo,String? relatedA,String? relatedB})async{
    _check();
    final memory=_memory();final topics=AcademicM02Rules.maps(memory['topics']);if(topics.length<2)throw StateError('Record at least two topics first.');
    final related=relatedA!=null&&relatedB!=null?topics.where((r)=>r['key']==relatedA||r['key']==relatedB).toList():topics;
    final choices=related.length==2?related:topics;
    final available=choices.map((r)=>r['key'].toString()).toSet();
    String? from=available.contains(suggestedFrom)?suggestedFrom:null,to=available.contains(suggestedTo)?suggestedTo:null;
    final selected=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(title:const Text('Confirm a prerequisite'),content:SizedBox(width:400,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
      const Text('Choose a topic you know should be studied before another. Concept matches and introductory/advanced labels are only hints, not proof of prerequisite direction. Confirm the order yourself.'),
      for(final first in [true,false])DropdownButtonFormField<String>(initialValue:first?from:to,isExpanded:true,decoration:InputDecoration(labelText:first?'Study first':'Then study'),items:[for(final r in choices)DropdownMenuItem(value:r['key'].toString(),child:Text('${r['course_id']} · ${r['topic']}',overflow:TextOverflow.ellipsis))],onChanged:(v)=>update((){if(first){from=v;}else{to=v;}})),
    ]))),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:from==null||to==null||from==to?null:()=>Navigator.pop(ctx,{'from':from,'to':to,'confirmed':true}),child:const Text('Confirm'))])));
    if(selected==null||!mounted)return;_check();
    final fresh=await AcademicM02Storage.read('brain_links',epoch);_check();if(!mounted)return;graphSettings=fresh;final current=_memory();final old=AcademicM02Rules.maps(current['links']);final valid=AcademicBrainR89.validatedLinks(AcademicM02Rules.maps(current['topics']).map((r)=>r['key'].toString()).toSet(),[...old,selected]);
    final stored=AcademicM02Rules.maps(fresh['links']);
    if(valid.length!=old.length+1||stored.length>=200||stored.any((r)=>r['from']==selected['from']&&r['to']==selected['to']))throw StateError('This prerequisite is duplicate, cyclic, no longer available or exceeds the 200-link limit.');
    final next=[...stored,selected];
    final allNodes=next.expand((r)=>[r['from'].toString(),r['to'].toString()]).toSet();
    if(!AcademicBrainR89.syncSizeAllowed(next))throw StateError('The prerequisite metadata exceeds the synchronization limit. Remove older links first.');
    if(AcademicBrainR89.validatedLinks(allNodes,next).length!=next.length)throw StateError('The full stored prerequisite graph has a duplicate or cycle. Remove invalid links first.');
    if(!await AcademicM02Storage.replaceIfCurrent('brain_links',fresh,{'links':next},epoch,allowAbsent:true))throw StateError('Prerequisites changed. Refresh and try again.');
    _check();if(mounted)setState(()=>graphSettings={'links':next});await AcademicChange056.refresh(generation:epoch,syncCloud:false);_check();
  }
  Future<void> _removeLink(Map<String,dynamic> link)async{
    _check();
    final fresh=await AcademicM02Storage.read('brain_links',epoch);_check();if(!mounted)return;final next=AcademicM02Rules.maps(fresh['links']).where((r)=>r['from']!=link['from']||r['to']!=link['to']).toList();
    if(!await AcademicM02Storage.replaceIfCurrent('brain_links',fresh,{'links':next},epoch,allowAbsent:true))throw StateError('Prerequisites changed. Refresh and try again.');
    _check();if(mounted)setState(()=>graphSettings={'links':next});await AcademicChange056.refresh(generation:epoch,syncCloud:false);_check();
  }
  Widget _graphPanel(Map<String,dynamic> memory){final topics=AcademicM02Rules.maps(memory['topics']);final labels={for(final r in topics)r['key']:r['topic']};
    final candidates=AcademicBrainR89.discoverTopics(topics,AcademicM02Rules.maps(graphSettings['links']));
    return ExpansionTile(title:Text('Academic memory · ${topics.length} observed topics'),subtitle:const Text('Private topic map and confirmed prerequisites'),children:[
      for(final r in topics.take(graphLimit))ListTile(title:Text(r['topic'].toString()),subtitle:Text('${r['course_id']} · ${(r['sources'] as List).join(', ')}${r['weak']==true?' · Review needed':''}${r['next_review_at']==null?'':' · Next review ${r['next_review_at'].toString().split('T').first}'}')),
      if(topics.length>graphLimit)TextButton(onPressed:()=>setState(()=>graphLimit+=30),child:const Text('Show more observed topics')),
      for(final r in AcademicM02Rules.maps(graphSettings['links']))ListTile(title:Text('${labels[r['from']]??'Unavailable topic'} → ${labels[r['to']]??'Unavailable topic'}'),trailing:IconButton(tooltip:'Remove prerequisite',onPressed:busy?null:()=>_run(()=>_removeLink(r)),icon:const Icon(Icons.delete_outline))),
      for(final pair in candidates)ListTile(title:Text('Related topics: ${labels[pair['a']]} / ${labels[pair['b']]}'),subtitle:Text('${pair['evidence']} Matched concepts: ${(pair['concepts'] as List).join(', ')}.${pair['review_needed']==true?' Recorded review need.':''}'),onTap:busy?null:()=>_run(()=>_editLink(suggestedFrom:pair['from']?.toString(),suggestedTo:pair['to']?.toString(),relatedA:pair['a'].toString(),relatedB:pair['b'].toString()))),
      OutlinedButton(onPressed:busy?null:()=>_run(()=>_editLink()),child:const Text('Link two topics')),
    ]);
  }
  Future<void> _overrideDay()async{
    final now=DateTime.now();final day=DateTime(now.year,now.month,now.day);
    final selected=await showDatePicker(context:context,initialDate:day,firstDate:day,lastDate:DateTime(day.year,day.month,day.day+13));
    if(selected==null||!mounted)return;_check();
    final n=await showDialog<int>(context:context,builder:(ctx)=>SimpleDialog(title:const Text('Available study minutes'),children:[for(final n in [0,15,30,45,60,90,120,150,180,240])SimpleDialogOption(onPressed:()=>Navigator.pop(ctx,n),child:Text(n==0?'Unavailable':'$n min'))]));
    if(n==null||!mounted)return;_check();await _saveHorizonOverrides(date:AcademicAutopilotM02.dayKey(selected),value:n);
  }
  Future<void> _saveHorizonOverrides({String? date,int? value})async{
    _check();
    final old=await AcademicM02Storage.read('brain_horizon_settings_r91',epoch);_check();
    final current=AcademicBrainR89.currentOverrides(old['overrides'],DateTime.now());
    final next=date==null?<String,int>{}:AcademicBrainR89.currentOverrides({...current,date:value},DateTime.now());
    if(date!=null&&!next.containsKey(date))throw StateError('Date availability is no longer in the planning horizon.');
    if(!await AcademicM02Storage.replaceIfCurrent('brain_horizon_settings_r91',old,{'overrides':next},epoch,allowAbsent:true))throw StateError('Date availability changed. Refresh and try again.');
    _check();await AcademicHorizonR103.request(epoch);_check();
    final saved=await AcademicM02Storage.read(AcademicHorizonR103.record,epoch);_check();
    if(mounted)setState((){horizonOverrides=next;horizonPreview=saved;});
  }
  Future<void> _generateHorizon()async{
    _check();
    if((commitmentStart==null)!=(commitmentEnd==null)||(commitmentStart!=null&&commitmentStart!>=commitmentEnd!))throw StateError('Choose both commitment times in chronological order.');
    final n=int.tryParse(minutes.text.trim());if(n==null)throw StateError('Enter available minutes.');
    final prior=await AcademicM02Storage.read(AcademicHorizonR103.record,epoch);_check();
    final availability=await AcademicM02Storage.read('brain_horizon_settings_r91',epoch);_check();
    final now=DateTime.now();final settings=<String,dynamic>{'enabled':autoOutlook&&AcademicHorizonR103.permitted(epoch),'budget':n,'start':availableStart,'end':availableEnd,'commitment_start':commitmentStart,'commitment_end':commitmentEnd};
    var next=AcademicHorizonR103.build(now,settings,AcademicBrainR89.currentOverrides(availability['overrides'],now),previous:prior);
    if(next['scheduled_minutes']==0)throw StateError('No feasible blocks. No allowance used.');
    await AcademicQuotaM24.use('autopilot');_check();
    if(!await AcademicM02Storage.replaceIfCurrent(AcademicHorizonR103.record,prior,next,epoch,allowAbsent:true,
      guard:()=>permitted&&jsonEncode(AcademicM02Storage.cached('brain_horizon_settings_r91',epoch))==jsonEncode(availability)&&(!autoOutlook||AcademicHorizonR103.permitted(epoch)),
      compute:(){
        final current=DateTime.now();
        next=AcademicHorizonR103.build(current,settings,AcademicBrainR89.currentOverrides(availability['overrides'],current),previous:prior);
        if(next['scheduled_minutes']==0)throw StateError('Availability or academic evidence changed; no feasible outlook could be saved.');
        next['generated_at']=current.toUtc().toIso8601String();next['auto_settings']=settings;
        return next;
      })) {
      throw StateError('Saved outlook or availability changed. Refresh before replacing it.');
    }
    _check();AcademicHorizonR103.acknowledgeManualSave(epoch);if(mounted)setState(()=>horizonPreview=next);
  }
  Future<void> _setAutoOutlook(bool value) async {
    _check();
    if(!value){
      final saved=await AcademicM02Storage.read(AcademicHorizonR103.record,epoch);
      final raw=saved['auto_settings'];
      if(raw is Map && raw['enabled']==true){
        final next=<String,dynamic>{...saved,'auto_settings':{...Map<String,dynamic>.from(raw),'enabled':false}};
        if(!await AcademicM02Storage.replaceIfCurrent(AcademicHorizonR103.record,saved,next,epoch))throw StateError('Outlook changed. Refresh and retry.');
        _check();if(mounted)setState(()=>horizonPreview=next);
      }
    }
    if(!value)AcademicHorizonR103.acknowledgeManualSave(epoch);
    if(mounted)setState(()=>autoOutlook=value);
  }
  Widget _horizonPanel()=>ExpansionTile(title:const Text('14-day study outlook'),subtitle:const Text('Saved advisory plan · optional automatic refresh'),children:[
    const Text('Generate to apply the study window and recurring commitment above. Date availability is saved privately and refreshes an enabled outlook. Uses your existing Autopilot allowance for manual generation; automatic updates are local and never mark work completed.'),
    if(AcademicHorizonR103.permitted(epoch))SwitchListTile(title:const Text('Automatically refresh next saved outlook'),subtitle:const Text('Generate to enable using your selected capacity. Turn off at any time. Refreshes locally; never marks work complete.'),value:autoOutlook,onChanged:busy?null:(v)=>_run(()=>_setAutoOutlook(v))),
    if(AcademicHorizonR103.pending(epoch))const StudyNoticeM08(message:'Automatic refresh needs another attempt. Verify the saved times and refresh before following them.'),
    if(horizonPreview['auto_settings'] is Map&&horizonPreview['auto_settings']['enabled']==true&&AcademicHorizonR103.permitted(epoch))OutlinedButton(onPressed:busy?null:()=>_run(()=>AcademicHorizonR103.request(epoch)),child:const Text('Refresh saved outlook now')),
    if(horizonPreview['refreshed_at']!=null)Text('Last automatic refresh: ${horizonPreview["refreshed_at"]}'),
    for(final e in horizonOverrides.entries)Text('${e.key}: ${e.value} min'),
    Wrap(spacing:8,children:[OutlinedButton(onPressed:busy?null:()=>_run(_overrideDay),child:const Text('Set date availability')),TextButton(onPressed:busy?null:()=>_run(()=>_saveHorizonOverrides()),child:const Text('Reset dates')),FilledButton(onPressed:busy?null:()=>_run(_generateHorizon),child:const Text('Generate outlook'))]),
    if(horizonPreview.isNotEmpty)Text('Saved ${horizonPreview['generated_at']??'earlier'} · ${autoOutlook&&AcademicHorizonR103.permitted(epoch)?'Automatic when generated and enabled':'Manual snapshot; regenerate after changes'} · verify current deadlines before using'),
    if(horizonPreview.isNotEmpty&&AcademicM02Rules.maps(horizonPreview['days']).isNotEmpty&&AcademicM02Rules.maps(horizonPreview['days']).first['date']!=AcademicAutopilotM02.dayKey(DateTime.now()))const Text('This outlook is from an earlier day. Refresh before following its time blocks.'),
    if(horizonPreview.isNotEmpty)Text('${horizonPreview['scheduled_minutes']} scheduled of ${horizonPreview['capacity_minutes']} available minutes'),
    for(final day in AcademicM02Rules.maps(horizonPreview['days']))ExpansionTile(title:Text('${day['date']} · ${day['scheduled_minutes']} min'),children:[for(final b in AcademicM02Rules.maps(day['blocks']))ListTile(title:Text(b['title'].toString()),subtitle:Text('${_clock(b['start_minute'] as int)}–${_clock(b['end_minute'] as int)} · ${b['coaching_reason']??'Suggested activity'}${b['horizon_carry']==true?' · Previously suggested; check remaining work':''}${b['overdue_recovery']==true?' · Overdue recovery':''}')),if(AcademicM02Rules.maps(day['blocks']).isEmpty)const Text('No suggested blocks.'),if(AcademicM02Rules.maps(day['unscheduled']).isNotEmpty)Text('${AcademicM02Rules.maps(day['unscheduled']).length} other eligible suggestions did not fit this day.')]),
  ]);
  Widget _mastery(){final memory=_memory();final mastery=AcademicM02Rules.maps(memory['mastery']);return StudyPanelM08(title:'Your revision priorities',icon:Icons.insights_outlined,children:[
    const Text('Recent evidence according to your academic insight allowance. Practice accuracy is based on your saved answer key; recall ratings are self-reported. No evidence means unknown mastery, not 0%.'),
    OutlinedButton.icon(onPressed:busy?null:()=>_run(_recommend),icon:const Icon(Icons.auto_awesome),label:const Text('Generate revision recommendations')),
    for(final r in recommendations.where((r)=>courseFilter==null||r['course_id']==courseFilter)) ListTile(title:Text("${r['difficult']==true?'Priority review':'Maintenance review'}: ${r['topic']}"),subtitle:Text('${r['course_code']} · ${AcademicM02Rules.day(r['due'] as DateTime)}')),
    ...[
      _graphPanel(memory),
      const Text('Course coaching · focus on recorded deadlines and weak areas'),
      for(final c in AcademicM02Rules.maps(memory['courses']).where((r)=>courseFilter==null||r['course_id']==courseFilter)) ExpansionTile(title:Text('${c['course_code']} — ${c['status']}'),subtitle:Text(c['next_action'].toString()),children:[
        Text('${c['weekly_minutes']} min in the last 7 days · ${c['prior_week_minutes']} min in the preceding 7 days · ${c['evidence_note']}'),
        if(AuthApi.hasUnlimitedAcademicUsage) Text(c['activity_forecast_explanation']?.toString()??'Forecast unavailable; use recorded activity only.'),
        if(c['pace_minutes']!=null)Text('Descriptive recent pace: ${c['pace_minutes']} min per week, based on ${c['pace_observed_days']} recorded days in the last two weeks. Not a forecast.'),
        Text(c['evidence_confidence'].toString()),
        Text(c['retention_explanation']?.toString()??'Standard spaced review timing.'),
        if(c['preferred_minutes']!=null)Text('Observed session length: suggested ${c["preferred_minutes"]} minute blocks.'),
        if(c['feedback_preferred_minutes']!=null)Text('Recorded feedback: ${c["feedback_preferred_minutes"]} minute blocks preferred.'),
        if(c['feedback_preferred_routine'] is String)Text('Completed trials favor ${AcademicAssistantR90.routineLabel(c["feedback_preferred_routine"] as String)} (advisory).'),
        for(final reason in (c['outlook_signals'] as List)) ListTile(dense:true,leading:const Icon(Icons.trending_up),title:Text(reason.toString())),
        if((c['prerequisite_topics'] as List).isNotEmpty)Text('Review linked prerequisite topics: ${(c["prerequisite_topics"] as List).join(", ")}'),
        for(final reason in (c['reasons'] as List)) ListTile(dense:true,leading:const Icon(Icons.info_outline),title:Text(reason.toString())),
        OutlinedButton(onPressed:busy?null:()=>setState((){courseFilter=c['course_id'].toString();weakOnly=false;tab=2;}),child:const Text('Practise this course')),
      ]),
    ],
    if(mastery.isEmpty)const StudyNoticeM08(message:'No topic evidence yet. Complete a recall activity or mock.',icon:Icons.insights_outlined),
    if(courseFilter!=null) TextButton(onPressed:busy?null:()=>setState(()=>courseFilter=null),child:const Text('Show all topics')),
    for(final r in mastery.where((r)=>courseFilter==null||r['course_id']==courseFilter))Card(child:ListTile(title:Text('${r['topic']} · ${r['course_code']}'),subtitle:Text('${r['needs_review']==true?'Review recommended':'Continue practice'} · ${r['evidence_note']} · ${r['unique_questions']} distinct questions\nPractice: ${r['correct_count']}/${r['scored_count']} correct${r['practice_accuracy']==null?'':' (${r['practice_accuracy']}%)'}\nRecall: ${r['hard_count']}/${r['recall_count']} difficult ratings'))),
  ]);
  }
  Future<void> _addQuestion()async{
    _check();if(questions.length>=200)throw StateError('Private bank limit: 200 questions.');
    final courses=CourseStorage.getCourses();if(courses.isEmpty)throw StateError('Add a course first.');
    final q=TextEditingController(),topic=TextEditingController(),source=TextEditingController(),explanation=TextEditingController();
    final options=List.generate(4,(_)=>TextEditingController());
    var course=courses.first;var correct=0;var authorized=false;String? message;
    Map<String,dynamic>? result;
    try{
      result=await showDialog<Map<String,dynamic>>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(
        title:const Text('Add private question'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
          DropdownButtonFormField<String>(initialValue:course.id,isExpanded:true,items:[for(final c in courses)DropdownMenuItem(value:c.id,child:Text(c.code,overflow:TextOverflow.ellipsis))],onChanged:(v)=>update(()=>course=courses.firstWhere((c)=>c.id==v)),decoration:const InputDecoration(labelText:'Course')),
          TextField(controller:topic,maxLength:160,decoration:const InputDecoration(labelText:'Topic')),
          TextField(controller:source,maxLength:500,decoration:const InputDecoration(labelText:'Actual source / year / reference')),
          TextField(controller:q,maxLength:2000,maxLines:3,decoration:const InputDecoration(labelText:'Question')),
          for(var i=0;i<4;i++)TextField(controller:options[i],maxLength:500,decoration:InputDecoration(labelText:'Option ${i+1}')),
          DropdownButtonFormField<int>(initialValue:correct,items:[for(var i=0;i<4;i++)DropdownMenuItem(value:i,child:Text('Option ${i+1}'))],onChanged:(v)=>update(()=>correct=v??0),decoration:const InputDecoration(labelText:'Correct option')),
          TextField(controller:explanation,maxLength:2000,maxLines:3,decoration:const InputDecoration(labelText:'Answer explanation')),
          CheckboxListTile(value:authorized,onChanged:(v)=>update(()=>authorized=v==true),title:const Text('I have permission to use this material privately.')),
          if(message!=null)Text(message!,style:TextStyle(color:Theme.of(ctx).colorScheme.error)),
        ])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancel')),FilledButton(onPressed:(){
          try{_check();final data=AcademicAutopilotM02.validateQuestion({'id':'q-${DateTime.now().microsecondsSinceEpoch}','course_id':course.id,'course_code':course.code,'course_name':course.title,'topic':topic.text.trim(),'question':q.text.trim(),'source':source.text.trim(),'explanation':explanation.text.trim(),'options':options.map((x)=>x.text.trim()).toList(),'correct_index':correct,'permission_confirmed':authorized});Navigator.pop(ctx,data);}catch(e){update(()=>message=e.toString());}
        },child:const Text('Save'))])));
    }finally{q.dispose();topic.dispose();source.dispose();explanation.dispose();for(final c in options){c.dispose();}}
    if(result!=null&&mounted){_check();await _savePractice({...practice,'questions':[...questions,result]});}
  }
  Future<void> _archiveQuestion(String id)async{
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Archive private question?'),content:const Column(mainAxisSize:MainAxisSize.min,children:[Text('This question will no longer be selected for new mocks. Previous attempt evidence stays available.'),SizedBox.shrink()]),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Archive'))]));
    if(ok!=true||!mounted)return;_check();await _savePractice({...practice,'questions':[for(final q in questions) if(q['id']==id) {...q,'archived':true} else q]});
  }
  List<Map<String,dynamic>> _eligibleQuestions(){
    final weak=mastery.where((r)=>r['needs_review']==true).map(AcademicAutopilotM02.topicKey).toSet();
    final courses=CourseStorage.getCourses().map((c)=>c.id).toSet();
    if(courseFilter!=null&&!courses.contains(courseFilter))return [];
    final filter=courseFilter;
    return questions.where((q)=>courses.contains(q['course_id'])&&(filter==null||q['course_id']==filter)&&q['archived']!=true&&(!weakOnly||weak.contains(AcademicAutopilotM02.topicKey(q)))).toList();
  }
  Future<void> _startMock([String mode='mock']) async {
    _check();if(quiz.isNotEmpty)throw StateError('Finish or cancel the current mock.');
    if(attempts.length>=2000)throw StateError('Private practice history is at its current technical capacity. Existing attempts remain available.');
    final available=_eligibleQuestions();if(available.isEmpty)throw StateError('No authorized private questions match this selection.');
    final next=AcademicBrainR89.selectQuestions(available,RevisionM02.attempts(practice),DateTime.now(),historyDays:AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14));
    if(next.isEmpty)throw StateError('No valid authorized questions match this selection.');
    if(mode=='weak_topic_revision'&&!weakOnly)throw StateError('Select weak topics first.');
    assessmentMode=mode;assessmentOperation=AcademicQuotaM24.operation();quiz=next;answers={};working={};latest={};
  }
  Future<void> _submit()async{
    if(quiz.isEmpty)throw StateError('Start a mock first.');
    final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Submit practice?'),content:Column(mainAxisSize:MainAxisSize.min,children:[Text('${answers.length}/${quiz.length} answered. Unanswered questions count as incorrect.')]),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Keep working')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Submit'))]));
    if(ok!=true||!mounted)return;_check();
    final result=AcademicAutopilotM02.score(quiz,answers,'attempt-${DateTime.now().microsecondsSinceEpoch}',DateTime.now(),working:working);
    await AcademicQuotaM24.use(assessmentMode,amount:assessmentMode=='past_questions'?quiz.length:1,operationId:assessmentOperation);
    _check();await _savePractice({...practice,'attempts':[...attempts,result]});if(!mounted)return;
    latest=result;quiz=[];answers={};working={};
  }
  String _answerText(Map<String,dynamic> r,String key){final index=r[key];final options=r['options'];return index is int&&options is List&&index>=0&&index<options.length?options[index].toString():'Unanswered or unavailable';}
  Widget _practice(){
    final courses=CourseStorage.getCourses();
    final selected=courseFilter;
    return StudyPanelM08(title:'Practice studio',icon:Icons.quiz_outlined,children:[
      const Text('Private device-only question bank. Source and permission are your declarations; Campus Walk has not verified institutional papers or answer keys. Use the separate online university catalogue for owner-reviewed enrolled-course content.'),
      StudyNoticeM08(message:'${questions.length} questions · ${attempts.length} saved attempts',icon:Icons.library_books_outlined),
      OutlinedButton(onPressed:busy?null:()async{if(!permitted)return;await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const InstitutionalQuestionsM02()));if(mounted)await _load();},child:const Text('University question bank')),
      if(quiz.isEmpty)...[
        OutlinedButton.icon(onPressed:busy?null:()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicFeatureR162(origin:'mock'))),icon:const Icon(Icons.auto_awesome),label:const Text('AI practice helper')),
        const Text('Adaptive practice prioritizes unresolved mistakes, due questions and previously unseen material across topics.'),
        OutlinedButton(onPressed:busy?null:()=>_run(_addQuestion),child:const Text('Add authorized question')),
        DropdownButtonFormField<String>(key:ValueKey(selected),initialValue:selected,isExpanded:true,decoration:const InputDecoration(labelText:'Course filter'),items:[const DropdownMenuItem<String>(value:null,child:Text('All courses')),for(final c in courses)DropdownMenuItem(value:c.id,child:Text(c.code)),if(selected!=null&&!courses.any((c)=>c.id==selected))DropdownMenuItem(value:selected,child:const Text('Previously selected course unavailable'))],onChanged:busy?null:(v)=>setState(()=>courseFilter=v)),
        SwitchListTile(title:const Text('Weak topics only'),value:weakOnly,onChanged:busy?null:(v)=>setState(()=>weakOnly=v)),
        FilledButton(onPressed:busy?null:()=>_run(_startMock),child:const Text('Start mock (up to 10 questions)')),
        OutlinedButton(onPressed:busy?null:()=>_run(()=>_startMock('past_questions')),child:const Text('Practice past questions')),
        OutlinedButton(onPressed:busy?null:()=>_run(()=>_startMock('topic_mastery')),child:const Text('Topic mastery assessment')),
        if(weakOnly) OutlinedButton(onPressed:busy?null:()=>_run(()=>_startMock('weak_topic_revision')),child:const Text('Target weak topics')),
        if(attempts.isNotEmpty)ExpansionTile(title:const Text('Saved mock attempts'),children:[
          for(final a in attempts.reversed)ListTile(title:Text('${a['correct']}/${a['total']} correct'),subtitle:Text(a['created_at'].toString()),onTap:busy?null:()=>setState(()=>latest=a)),
        ]),
        ExpansionTile(title:const Text('Manage private questions'),children:[
          for(final q in questions.where((q)=>q['archived']!=true))ListTile(title:Text(q['question'].toString()),subtitle:Text('${q['course_code']} · ${q['source']}'),trailing:IconButton(tooltip:'Archive question',onPressed:busy?null:()=>_run(()=>_archiveQuestion(q['id'].toString())),icon:const Icon(Icons.archive_outlined))),
        ]),
      ]else...[
        StudyProgressM08(value:answers.length,target:quiz.length,label:'${answers.length}/${quiz.length} answered'),
        for(final q in quiz)StudyPanelM08(title:q['question'].toString(),icon:Icons.help_outline,children:[for(var i=0;i<4;i++)StudyAnswerM08(index:i,label:(q['options'] as List)[i].toString(),selected:answers[q['id'].toString()]==i,onPressed:busy?null:(){if(permitted)setState(()=>answers[q['id'].toString()]=i);}),if(RegExp(r'^(calculate|compute|evaluate)\s',caseSensitive:false).hasMatch(q['question'].toString()))TextFormField(key:ValueKey('work-${q['id']}'),initialValue:working[q['id'].toString()]??'',maxLength:180,enabled:!busy,decoration:const InputDecoration(labelText:'Optional expression used (private practice)'),onChanged:(v){if(permitted)working[q['id'].toString()]=v;})]),
        FilledButton(onPressed:busy?null:()=>_run(_submit),child:const Text('Submit mock')),
        OutlinedButton(onPressed:busy?null:()=>_run(()async{final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Discard unfinished mock?'),content:const Column(mainAxisSize:MainAxisSize.min,children:[Text('Unsaved answers will be lost.'),SizedBox.shrink()]),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Continue')),TextButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Discard'))]));if(ok==true&&mounted){_check();quiz=[];answers={};working={};}}),child:const Text('Cancel mock')),
      ],
      if(latest.isNotEmpty)...[
        StudyProgressM08(value:(latest['correct'] as num?)??0,target:(latest['total'] as num?)??0,label:'Practice score: ${latest['correct']}/${latest['total']}'),
        for(final r in AcademicM02Rules.maps(latest['results']))Card(child:ListTile(title:Text(r['question'].toString()),subtitle:Text('${r['correct']==true?'Correct':'Needs revision'}\nYour answer: ${_answerText(r,'chosen_index')}\nCorrect: ${_answerText(r,'correct_index')}\n${r['explanation']}\nSource: ${r['source']}'))),
      ],
    ]);
  }
  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'academic_coach',builder:_buildContent);
  Widget _buildContent(BuildContext context)=>Scaffold(appBar:AppBar(title: Text(['Academic Autopilot','Topic Mastery','Past Questions & Mocks'][tab]), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: ['Academic Autopilot','Topic Mastery','Past Questions & Mocks'][tab], steps: [
      const ['Record your courses and deadlines in the planner.', 'Set available study time and generate a plan.', 'Review blocks; record progress in the original study tools.', 'For a 14-day outlook, set date availability and generate. Eligible Plus users can opt in to local automatic refresh.'],
      const ['Review mastery based on your recorded recall and practice.', 'Select weak topics to revise and practise.', 'Return after practice to review updated evidence.'],
      const ['Choose practice or mock mode and a course.', 'Use available questions and answer each item.', 'Review results and revisit weak topics.'],
    ][tab])))),body:!permitted?const StudyAccessM08(message:'Eligible academic access required.'):loading?const Center(child:CircularProgressIndicator()):StudyPageM08(children:[
    const StudyHeroM08(title: 'Make time for what matters', subtitle: 'Build a study plan, revisit weak topics and practise at your pace.', icon: Icons.auto_awesome, eyebrow: 'ACADEMIC AUTOPILOT'),
    if(error!=null)StudyNoticeM08(message:error!,error:true),if(busy)const LinearProgressIndicator(),
    if(tab!=2) OutlinedButton.icon(onPressed:busy?null:()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicFeatureR162(origin:'coach'))),icon:const Icon(Icons.auto_awesome),label:const Text('AI study explanation / practice')),
    OutlinedButton.icon(onPressed:busy?null:()=>_run(() async {await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>AcademicAssistantScreenR90(initialCourseId:courseFilter)));if(mounted&&permitted)await _load();}),icon:const Icon(Icons.psychology_outlined),label:const Text('Ask your academic coach')),
    OutlinedButton.icon(onPressed:busy?null:()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicAllowancesM24())),icon:const Icon(Icons.offline_bolt_outlined),label:const Text('Usage and offline allowances')),
    Wrap(spacing:8,runSpacing:6,children:[for(final item in [(0,'Autopilot'),(1,'Topic mastery'),(2,'Past questions & mocks')])ChoiceChip(label:Text(item.$2),selected:tab==item.$1,onSelected:busy?null:(_)=>setState(()=>tab=item.$1))]),
    if(tab==0)_autopilot() else if(tab==1)_mastery() else _practice(),
  ]));
}
