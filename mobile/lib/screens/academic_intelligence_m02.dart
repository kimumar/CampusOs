import 'academic_feature_r162.dart';
import '../services/revision_m02.dart';
import '../services/academic_change056.dart';
import '../services/course_storage.dart';
import '../services/academic_brain_r89.dart';
import '../widgets/sponsor_placement_r70.dart';
import 'academic_allowances_m24.dart';
import '../widgets/remote_feature_gate_r36.dart';
import 'package:flutter/material.dart';
import 'academic_coach_m02.dart';
import 'focus_study_screen.dart';
import '../services/academic_m02_rules.dart';
import '../services/academic_m02_storage.dart';
import '../services/academic_recovery_m08.dart';
import '../services/academic_task_storage.dart';
import '../services/auth_api.dart';
import '../services/recall_storage.dart';
import '../services/study_session_storage.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';

class AcademicIntelligenceM02 extends StatefulWidget {
  const AcademicIntelligenceM02({super.key,this.initialSection=0,this.openRecovery=false,this.confirmAssistantPlan=false,this.initialMinutes=90});
  final bool openRecovery,confirmAssistantPlan;
  final int initialMinutes;
  final int initialSection;
  @override
  State<AcademicIntelligenceM02> createState()=>_AcademicIntelligenceM02State();
}

class _AcademicIntelligenceM02State extends State<AcademicIntelligenceM02> with WidgetsBindingObserver {
  final int epoch=AuthApi.sessionGeneration;
  final _topics=TextEditingController();
  final _available=TextEditingController(text:'90');
  final _estimate=TextEditingController(text:'45');
  bool loading=true, busy=false, dueOnly=true, _reading=false;
  int section=0;
  String? error, examId;
  Map<String,dynamic> state={}, bank={}, comeback={};
  List<Map<String,dynamic>> exams=[], recall=[], study=[], queuedTopics=[];
  Map<String,int> availability={};
  bool get accessible=>epoch==AuthApi.sessionGeneration && AuthApi.hasAcademicIntelligence;
  Map<String,dynamic> get plan=>state['plan'] is Map ? Map<String,dynamic>.from(state['plan'] as Map) : {};
  Set<String> get done=>(state['done'] is List ? state['done'] as List : []).map((x)=>x.toString()).toSet();
  String get planKey=>state['plan_key']?.toString()??'';
  Set<String> get timedDone=>AcademicM02Rules.timedRescueBlocks(plan,planKey,study,DateTime.now());
  String _newPlanKey()=>DateTime.now().toUtc().microsecondsSinceEpoch.toString();
  Future<void> _studyBlock(Map<String,dynamic> block) async {
    _check();
    if(planKey.isEmpty)await _saveExam({...state,'plan_key':_newPlanKey()});
    if(!mounted)return;_check();
    final topics=AcademicM02Rules.maps(plan['topics']).where((t)=>t['id']==block['topic_id']).toList();
    final binding=state['exam_bindings'];
    final exam=topics.length==1?AcademicM02Rules.currentExam(topics.single,AcademicTaskStorage.all(includeDone:false),binding is Map?Map<String,dynamic>.from(binding):{},DateTime.now()):null;
    if(exam==null)throw StateError('This exam has changed or is no longer current. Review your plan first.');
    final id='m02-rescue::$planKey::${block['block_key']}';
    await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>FocusStudyScreen(missionId:id,title:'Exam Rescue: ${block['topic']}',initialTopic:'${block['topic']}',courseId:exam['course_id']?.toString()??'')));
    if(mounted)await _load();
  }

  @override
  void initState(){super.initState();_available.text=widget.initialMinutes.clamp(15,240).toString();AcademicRecoveryM08.editors++;WidgetsBinding.instance.addObserver(this);section=widget.initialSection;_load();}
  @override
  void dispose(){AcademicRecoveryM08.editors--;WidgetsBinding.instance.removeObserver(this);_topics.dispose();_available.dispose();_estimate.dispose();super.dispose();}
  @override
  void didChangeAppLifecycleState(AppLifecycleState value){if(value==AppLifecycleState.resumed && mounted && !busy && accessible)_load();}
  void _check(){AcademicM02Storage.requireAccess(epoch);if(!AuthApi.remoteFeatureEnabled('exam_rescue'))throw StateError('Feature access changed.');}
  Future<void> _load() async {
    if(_reading||!mounted)return;_reading=true;
    try {
      _check();
      await AcademicTaskStorage.initialize(); await CourseStorage.initialize(); await RecallStorage.initialize(); await StudySessionStorage.initialize();
      final p=await AcademicM02Storage.read('exam',epoch);
      final b=await AcademicM02Storage.read('bank',epoch);
      final c=await AcademicM02Storage.read('comeback',epoch);
      _check(); if(!mounted)return;
      final now=DateTime.now(); final today=DateTime(now.year,now.month,now.day);
      setState((){
        if(loading){if(p['daily_minutes'] is int)_available.text=p['daily_minutes'].toString();availability=AcademicM02Rules.rescueAvailability(p['availability']);}
        state=p;bank=b;comeback=c;
        exams=AcademicTaskStorage.all(includeDone:false).where((t){final d=DateTime.tryParse(t['due_at']?.toString()??'')?.toLocal();return {'exam','test'}.contains(t['kind'])&&d!=null&&d.isAfter(today);}).toList();
        if(!exams.any((x)=>x['id'].toString()==examId))examId=exams.isEmpty?null:exams.first['id'].toString();
        recall=RecallStorage.all();study=StudySessionStorage.all();loading=false;error=null;
      });
      if(!widget.confirmAssistantPlan && !busy && state['auto_replan']==true && AuthApi.onlineSessionVerified && AcademicM02Rules.missedBlocks(plan,{...done,...timedDone},now)){
        final budget=state['daily_minutes'];
        if(budget is int && budget>=15 && budget<=180 && state['auto_attempt_day']!=AcademicM02Rules.day(now)){
          _available.text=budget.toString();
          await _run(() async {await _saveExam({...state,'auto_attempt_day':AcademicM02Rules.day(now)});await _replan();});
        }
      }
    } catch(_){if(mounted)setState((){loading=false;error='Cannot load Academic Intelligence. Reopen or retry with eligible access.';});}finally{_reading=false;}
  }
  Future<void> _run(Future<void> Function() action) async {
    if(busy)return;
    setState((){busy=true;error=null;});
    try{await AuthApi.requireProtectedStudyAccess();_check();await action();_check();if(mounted)setState((){});}
    catch(e){if(mounted){setState(()=>error=e.toString());if(e is CampusAuthHttpException&&e.code=='free_quota_exhausted')showAcademicAllowanceNotice(context,e);}}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _saveExam(Map<String,dynamic> value) async {await AcademicM02Storage.write('exam',value,epoch);if(mounted)state=value;
    await AcademicChange056.refresh(generation:epoch,syncCloud:false);}
  int _dailyMinutes(){final n=int.tryParse(_available.text.trim());if(n==null||n<15||n>180)throw StateError('Enter 15–180 available minutes per day.');return n;}
  List<Map<String,dynamic>> _currentTopics() {
    final names=_topics.text.split('\n').map((s)=>s.trim()).where((s)=>s.isNotEmpty).toList();
    final estimate=int.tryParse(_estimate.text.trim());
    if(names.isEmpty||names.length>100||names.any((s)=>s.length>160)||estimate==null||estimate<15||estimate>240||examId==null)throw StateError('Choose an exam and enter 1–100 topics, 15–240 minutes each.');
    final exam=exams.firstWhere((x)=>x['id'].toString()==examId);
    final date=DateTime.parse(exam['due_at'].toString()).toLocal();
    final course=CourseStorage.getCourses().where((c)=>c.id==exam['course_id']).toList();
    return [for(var i=0;i<names.length;i++) <String,dynamic>{'id':'topic-${examId!}-${i+1}','topic':names[i],'exam_date':AcademicM02Rules.day(date),'course_code':exam['course_code']??'','course_name':exam['course_name']??'','estimated_minutes':estimate,'local_exam_id':examId,if(course.length==1)'credit_units':course.single.units.clamp(1,10).toInt()}];
  }
  Future<void> _queueTopics() async {
    final fresh=_currentTopics();
    final remaining=queuedTopics.where((t)=>t['local_exam_id']!=examId).toList();
    if(remaining.length+fresh.length>100)throw StateError('A combined plan supports at most 100 topics.');
    queuedTopics=[...remaining,...fresh];_topics.clear();
  }
  Future<bool> _reviewPlan(Map<String,dynamic> result) async {
    if(!widget.confirmAssistantPlan)return true;
    if(!mounted)return false;
    return await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Confirm reviewed rescue plan'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[for(final d in AcademicM02Rules.maps(result['schedule'])) Text("${d['date']} · ${d['total_minutes']} minutes"),for(final d in AcademicM02Rules.maps(result['schedule'])) for(final b in AcademicM02Rules.maps(d['blocks'])) Text("${b['topic']} · ${b['minutes']} min")])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Save reviewed plan'))]))==true;
  }
  Future<void> _saveReviewed(Map<String,dynamic> prior,Map<String,dynamic> next) async {
    await AuthApi.requireProtectedStudyAccess();_check();
    if(!await AcademicM02Storage.replaceIfCurrent('exam',prior,next,epoch,allowAbsent:true))throw StateError('Rescue plan changed. Review again.');
    if(mounted)state=next;await AcademicChange056.refresh(generation:epoch,syncCloud:false);
  }
  Future<void> _generate() async {
    final prior=Map<String,dynamic>.from(state);
    final entered=_topics.text.trim().isEmpty?<Map<String,dynamic>>[]:_currentTopics();
    final topics=[...queuedTopics.where((t)=>entered.isEmpty||t['local_exam_id']!=examId),...entered];
    if(topics.isEmpty||topics.length>100)throw StateError('Queue or enter 1–100 topics.');
    for(final topic in topics){
      final matching=exams.where((e)=>e['id'].toString()==topic['local_exam_id']);
      if(matching.length!=1||AcademicM02Rules.day(DateTime.parse(matching.first['due_at'].toString()).toLocal())!=topic['exam_date'])throw StateError('A queued exam has changed. Clear the queue and enter its updated topics.');
    }
    if(plan.isNotEmpty){final ok=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Replace current rescue plan?'),content:const Column(mainAxisSize:MainAxisSize.min,children:[Text('The current plan and its checkmarks will be replaced. Existing courses and academic records are unaffected.'),SizedBox.shrink()]),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Replace'))]));if(ok!=true)return;}
    _check(); final result=await AuthApi.examRescueM02(topics,_dailyMinutes(),availability:availability);
    if(result['scheduled_minutes']==0)throw StateError('No feasible study time before these examinations. Adjust availability. The previous plan is unchanged.');
    if(!mounted||!await _reviewPlan(result)||!mounted)return;_check();
    if(!AcademicM02Rules.rescueCurrent(topics,AcademicTaskStorage.all(includeDone:false),{for(final t in topics)t['id'].toString():t['local_exam_id']},DateTime.now()))throw StateError('An examination changed while planning. Existing plan preserved.');
    await _saveReviewed(prior,{'plan':result,'plan_key':_newPlanKey(),'done':<String>[],'prior_completed_minutes':0,'daily_minutes':_dailyMinutes(),'availability':availability,'exam_bindings':{for(final t in topics)t['id'].toString():t['local_exam_id']},'auto_replan':state['auto_replan']==true});queuedTopics=[];_topics.clear();
  }
  Future<void> _replan() async {
    final prior=Map<String,dynamic>.from(state);
    await StudySessionStorage.initialize();_check();study=StudySessionStorage.all();
    final topics=AcademicM02Rules.remainingTopics(plan,{...done,...timedDone},timedMinutes:AcademicM02Rules.timedRescueMinutes(plan,planKey,study,DateTime.now()));
    if(topics.isEmpty)throw StateError('No remaining study time to replan.');
    if(!AcademicM02Rules.rescueCurrent(topics,AcademicTaskStorage.all(includeDone:false),state['exam_bindings'],DateTime.now()))throw StateError('An examination changed or expired. Review the recorded exams before replacing this plan.');
    final old=AcademicM02Rules.maps(plan['topics']).fold<int>(0,(n,t)=>n+(t['estimated_minutes'] as int));
    final remaining=topics.fold<int>(0,(n,t)=>n+(t['estimated_minutes'] as int));
    final result=await AuthApi.examRescueM02(topics,_dailyMinutes(),catchUp:true,availability:availability);
    if(result['scheduled_minutes']==0)throw StateError('No feasible study time. Existing progress and plan preserved.');
    if(!mounted||!await _reviewPlan(result)||!mounted)return;_check();
    if(!AcademicM02Rules.rescueCurrent(topics,AcademicTaskStorage.all(includeDone:false),state['exam_bindings'],DateTime.now()))throw StateError('An examination changed while planning. Existing plan preserved.');
    await _saveReviewed(prior,{...state,'availability':availability,'plan':result,'plan_key':_newPlanKey(),'done':<String>[],'prior_completed_minutes':(state['prior_completed_minutes'] as int? ?? 0)+old-remaining,'daily_minutes':_dailyMinutes(),'auto_replan':state['auto_replan']==true,'auto_attempt_day':state['auto_attempt_day']});
  }
  Future<void> _mark(String key,bool value) async {
    final next=done;if(value){next.add(key);}else{next.remove(key);}
    await _saveExam({...state,'done':next.toList()});
  }
  Future<void> _review(Map<String,dynamic> entry,String rating) async {
    final id=entry['id'].toString();final existing=bank[id];
    final prior=existing is Map ? (existing['interval'] as int? ?? 0) : 0;
    final interval=AcademicM02Rules.interval(rating,prior);
    final next={...bank,id:{'interval':interval,'rating':rating,'reviewed_at':DateTime.now().toUtc().toIso8601String(),'due':DateTime.now().add(Duration(days:interval)).toIso8601String()}};
    await AcademicM02Storage.write('bank',next,epoch);if(mounted)bank=next;
    await AcademicChange056.refresh(generation:epoch,syncCloud:false);
  }
  Future<void> _startComeback() async {
    final next=<String,dynamic>{'started':AcademicM02Rules.day(DateTime.now()),'reflections':<String>[]};
    await AcademicM02Storage.write('comeback',next,epoch);if(mounted)comeback=next;
  }
  Future<void> _reflect(String day,bool selected) async {
    final dates=(comeback['reflections'] is List ? comeback['reflections'] as List : []).map((x)=>x.toString()).toSet();
    if(selected){dates.add(day);}else{dates.remove(day);}
    final next={...comeback,'reflections':dates.toList()};await AcademicM02Storage.write('comeback',next,epoch);if(mounted)comeback=next;
  }
  Widget _section(String title,List<Widget> children)=>StudyPanelM08(title:title,icon:section==0?Icons.event_note:section==1?Icons.psychology_outlined:Icons.flag_outlined,children:children);
  Future<void> _editAvailability() async {
    final now=DateTime.now();final today=DateTime(now.year,now.month,now.day);
    final picked=await showDatePicker(context:context,initialDate:today,firstDate:today,lastDate:today.add(const Duration(days:365)));
    if(picked==null||!mounted||!accessible)return;
    final key=AcademicM02Rules.day(picked);final values=[0,15,30,45,60,75,90,120,150,180];
    final selected=await showDialog<int>(context:context,builder:(ctx)=>SimpleDialog(title:Text('Available minutes on $key'),children:[for(final value in values)SimpleDialogOption(onPressed:()=>Navigator.pop(ctx,value),child:Text(value==0?'Unavailable': '$value minutes'))]));
    if(selected==null||!mounted||!accessible)return;
    setState(()=>availability={for(final e in availability.entries)if(e.key.compareTo(AcademicM02Rules.day(today))>=0)e.key:e.value,key:selected});
  }
  Widget _exam()=>_section('Exam Rescue',[
    OutlinedButton.icon(onPressed:busy?null:()=>Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicFeatureR162(origin:'exam_rescue'))),icon:const Icon(Icons.auto_awesome),label:const Text('AI explanation for revision material')),
    const Text('Generating sends the selected topic names, exam date and time estimates to the Campus Walk server. Your saved plan stays on this device.'),
    if(exams.isEmpty)const Text('Add an upcoming exam or test in Academic Planner first.') else DropdownButtonFormField<String>(initialValue:examId,isExpanded:true,decoration:const InputDecoration(labelText:'Recorded exam'),items:[for(final e in exams) DropdownMenuItem(value:e['id'].toString(),child:Text(e['title'].toString(),overflow:TextOverflow.ellipsis))],onChanged:busy?null:(v)=>setState(()=>examId=v)),
    TextField(controller:_topics,maxLines:4,decoration:const InputDecoration(labelText:'Revision topics (one per line)')),
    TextField(controller:_estimate,keyboardType:TextInputType.number,decoration:const InputDecoration(labelText:'Estimated minutes per topic')),
    TextField(controller:_available,keyboardType:TextInputType.number,decoration:const InputDecoration(labelText:'Available minutes per day after other commitments')),
    ExpansionTile(title:const Text('Date-specific study availability'),subtitle:const Text('Override the daily budget for busy or free days'),children:[
      OutlinedButton(onPressed:busy?null:_editAvailability,child:const Text('Set availability for a date')),
      for(final e in (availability.entries.toList()..sort((a,b)=>a.key.compareTo(b.key)))) ListTile(title:Text(e.key),subtitle:Text(e.value==0?'Unavailable':'${e.value} minutes'),trailing:IconButton(tooltip:'Remove override',onPressed:busy?null:()=>setState(()=>availability=({...availability}..remove(e.key))),icon:const Icon(Icons.close))),
    ]),
    OutlinedButton(onPressed:busy||examId==null?null:()=>_run(_queueTopics),child:const Text('Queue selected exam topics')),
    if(queuedTopics.isNotEmpty)...[Text('${queuedTopics.length} queued topics across ${queuedTopics.map((t)=>t['local_exam_id']).toSet().length} exams'),for(final t in queuedTopics.take(10))Text('${t['course_code']} — ${t['topic']}'),TextButton(onPressed:busy?null:()=>setState(()=>queuedTopics=[]),child:const Text('Clear queued topics'))],
    FilledButton(onPressed:busy||(examId==null&&queuedTopics.isEmpty)?null:()=>_run(_generate),child:const Text('Generate rescue plan')),
    if(plan.isNotEmpty)...[
      StudyProgressM08(value:(plan['scheduled_minutes'] as num?)??0,target:((plan['scheduled_minutes'] as num?)??0)+((plan['shortfall_minutes'] as num?)??0),label:'Scheduled: ${plan['scheduled_minutes']} min · Unscheduled: ${plan['shortfall_minutes']} min · Previously completed: ${state['prior_completed_minutes']??0} min'),
      for(final c in AcademicM02Rules.maps(plan['course_summary'])) ListTile(title:Text('${c['course_code']} · ${c['exam_date']}'),subtitle:Text('${c['scheduled_minutes']} / ${c['required_minutes']} min planned before exam')),
      SwitchListTile(title:const Text('Automatically recover missed blocks'),value:state['auto_replan']==true,onChanged:busy?null:(v)=>_run(()=>_saveExam({...state,'auto_replan':v,'daily_minutes':_dailyMinutes()}))),
      OutlinedButton(onPressed:busy?null:()=>_run(_replan),child:const Text('Replan unfinished work')),
      for(final d in AcademicM02Rules.maps(plan['schedule']))...[StudyNoticeM08(message:'${d['date']} · ${d['total_minutes']} min',icon:Icons.calendar_today_outlined),for(final b in AcademicM02Rules.maps(d['blocks'])) ...[CheckboxListTile(value:done.contains(b['block_key'])||timedDone.contains(b['block_key']),onChanged:busy||timedDone.contains(b['block_key'])?null:(v)=>_run(()=>_mark(b['block_key'].toString(),v==true)),title:Text('${b['topic']}'),subtitle:Text("${b['minutes']} minutes · ${b['course_code']} · ${timedDone.contains(b['block_key'])?'Timed block complete':done.contains(b['block_key'])?'Self-confirmed':'Not complete'}")),if(!timedDone.contains(b['block_key'])&&!done.contains(b['block_key']))TextButton(onPressed:busy?null:()=>_run(()=>_studyBlock(b)),child:const Text('Study block'))]],
      for(final t in AcademicM02Rules.maps(plan['unscheduled']))Text('${t['topic']}: ${t['remaining_minutes']} min not scheduled. ${t['reason']}'),
    ],
  ]);
  Widget _bank(){
    final now=DateTime.now();
    final all=RevisionM02.dueItems(recall,[],bank,now,includeMaintenance:true,dueBy:now.add(const Duration(days:365))).where((e)=>e['difficult']==true||bank.containsKey(e['id']?.toString())).toList();
    final active=CourseStorage.getCourses().map((c)=>c.id).toSet();
    bool eligible(Map<String,dynamic> r)=>AcademicBrainR89.live(r)&&(AcademicBrainR89.text(r['course_id']).isEmpty||active.contains(AcademicBrainR89.text(r['course_id'])));
    final entries=all.where((e)=>!dueOnly||(eligible(e)&&!(e['due'] as DateTime).isAfter(now))).toList();
    return _section('Mistake Bank & revision',[
      const Text('Uses your existing private recall history. Ratings are self-assessments, not verified grades.'),
      OutlinedButton(onPressed:busy?null:()async{if(!accessible)return;await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicCoachM02(initialTab:2,targetWeakTopics:true)));if(mounted)await _load();},child:const Text('Practise weak mock topics')),
      SwitchListTile(title:const Text('Show due questions only'),value:dueOnly,onChanged:busy?null:(v)=>setState(()=>dueOnly=v)),
      if(entries.isEmpty)Text(all.isEmpty?'No difficult recall questions recorded yet.':'No questions due. Turn off the filter to see future reviews.'),
      for(final e in entries.take(100)) ExpansionTile(title:Text(e['question']?.toString()??'Question'),subtitle:Text(eligible(e)?'Next review: ${AcademicM02Rules.day((e['due'] as DateTime).toLocal())}':'Archived history'),children:[
        Text(e['reference_answer']?.toString().isNotEmpty==true?e['reference_answer'].toString():'No reference answer saved. Check your source notes.'),
        Wrap(spacing:4,children:[for(final r in ['Again','Hard','Good','Easy']) OutlinedButton(onPressed:busy||!eligible(e)?null:()=>_run(()=>_review(e,r)),child:Text(r))]),
      ]),
      if(entries.length>100)const Text('Showing the first 100 recorded difficult questions.'),
    ]);
  }
  Widget _comeback(){
    final start=DateTime.tryParse(comeback['started']?.toString()??'');
    final now=DateTime.now();final today=DateTime(now.year,now.month,now.day);
    final dayNumber=start==null?0:DateTime.utc(today.year,today.month,today.day).difference(DateTime.utc(start.year,start.month,start.day)).inDays+1;
    final reflected=(comeback['reflections'] is List?comeback['reflections'] as List:[]).map((x)=>x.toString()).toSet();
    var completed=0;
    if(start!=null){for(var i=0;i<30&&i<dayNumber;i++){final d=AcademicM02Rules.day(DateTime(start.year,start.month,start.day+i));final e=AcademicM02Rules.dailyEvidence(d,study,recall);if((e['minutes']!>=25?1:0)+(e['recall']!>=1?1:0)+(reflected.contains(d)?1:0)>=2)completed++;}}
    final evidence=AcademicM02Rules.dailyEvidence(AcademicM02Rules.day(today),study,recall);
    return _section('30-Day Academic Comeback',[
      const Text('Personal progress on this device only. No grades, cash rewards or verified badges are issued.'),
      if(start==null)FilledButton(onPressed:busy?null:()=>_run(_startComeback),child:const Text('Start comeback')) else ...[
        StudyProgressM08(value:completed,target:30,label:'$completed / 30 days completed · 24-day consistency target'),
        if(dayNumber>=1&&dayNumber<=30)...[Text('Day $dayNumber · ${AcademicM02Rules.focus(dayNumber)}'),Text('Timed study: ${evidence['minutes']} / 25 min'),Text('Recall attempts: ${evidence['recall']} / 1'),CheckboxListTile(title:const Text('I reflected on my learning today'),value:reflected.contains(AcademicM02Rules.day(today)),onChanged:busy?null:(v)=>_run(()=>_reflect(AcademicM02Rules.day(today),v==true)))] else const Text('Programme period ended. Review your consistency progress.'),
      ],
    ]);
  }
  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'exam_rescue',builder:_buildContent);
  Widget _buildContent(BuildContext context)=>Scaffold(appBar:AppBar(title:Text(['Exam Rescue','Mistake Bank','Comeback'][section]),bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: ['Exam Rescue','Mistake Bank','Comeback'][section], steps: [
      const ['Record an examination in Academic Planner.', 'Choose the exam and enter topics and available study time.', 'Generate a rescue plan and work through the blocks.'],
      const ['Review mistakes recorded from practice.', 'Filter due items and revise the relevant topics.', 'Record genuine revision progress.'],
      const ['Review your recent academic progress.', 'Start or resume a comeback plan.', 'Complete real study activities to rebuild consistency.'],
    ][section]))),actions:[IconButton(tooltip:'Refresh',onPressed:busy?null:_load,icon:const Icon(Icons.refresh))]),body:!accessible?const StudyAccessM08(message:'Sign in to use Academic Intelligence.'):loading?const Center(child:CircularProgressIndicator()):StudyPageM08(children:[const StudyHeroM08(title:'Small steps. Stronger results.',subtitle:'Rescue your exam plan, revise difficult questions and rebuild your study rhythm.',icon:Icons.school_outlined,eyebrow:'ACADEMIC INTELLIGENCE',tone:StudyToneM08.tertiary),if(error!=null)StudyNoticeM08(message:error!,error:true),if(busy)const LinearProgressIndicator(),OutlinedButton(onPressed:busy?null:() async {if(!accessible)return;await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicCoachM02()));if(mounted)await _load();},child:const Text('Academic Autopilot, mastery & mocks')),Wrap(spacing:8,runSpacing:6,children:[for(final item in [(0,'Exam Rescue'),(1,'Mistake Bank'),(2,'Comeback')]) ChoiceChip(label:Text(item.$2),selected:section==item.$1,onSelected:busy?null:(_)=>setState(()=>section=item.$1))]),if(section==0)const SponsorPlacementR70(placement:'exam_rescue'),if(section==0 && widget.openRecovery) StudyPanelM08(title:'Catch up on missed exam blocks',icon:Icons.history,children:[const Text('Recover the unfinished work in your current rescue plan. Your completed blocks are preserved.'),if(plan.isEmpty)const Text('Create a rescue plan below first.') else FilledButton(onPressed:busy?null:()=>_run(_replan),child:const Text('Replan unfinished work'))]),if(section==0)_exam() else if(section==1)_bank() else _comeback()]));
}
