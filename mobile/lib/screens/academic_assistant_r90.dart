import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'dart:convert';
import 'package:crypto/crypto.dart';
import '../services/academic_assistant_r90.dart';
import '../services/academic_change056.dart';
import '../services/academic_horizon_r103.dart';
import '../services/intervention_learning_r101.dart';
import '../services/academic_brain_r89.dart';
import '../services/academic_m02_rules.dart';
import '../services/academic_m02_storage.dart';
import '../services/academic_quota_m24.dart';
import '../services/academic_task_storage.dart';
import '../services/auth_api.dart';
import '../services/study_reuse_m35b.dart';
import '../services/account_scope.dart';
import '../services/course_storage.dart';
import '../services/lesson_notes_storage.dart';
import '../services/recall_storage.dart';
import '../services/revision_m02.dart';
import '../services/study_session_storage.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/study_visual_m08.dart';
import 'academic_coach_m02.dart';
import 'academic_intelligence_m02.dart';
import 'academic_planner_screen.dart';
import 'courses_screen.dart';
import 'cgpa_simulator_screen.dart';

class AcademicAssistantScreenR90 extends StatefulWidget {
  const AcademicAssistantScreenR90({super.key,this.initialCourseId});
  final String? initialCourseId;
  @override State<AcademicAssistantScreenR90> createState()=>_AcademicAssistantScreenR90State();
}
class _AcademicAssistantScreenR90State extends State<AcademicAssistantScreenR90> with WidgetsBindingObserver {
  final epoch=AuthApi.sessionGeneration;
  final question=TextEditingController(),excerpt=TextEditingController(),generationQuestion=TextEditingController();
  Map<String,dynamic> memory={},interventions={},answer={},generated={},savedPlan={};
  List<Map<String,dynamic>> adaptiveEvidence=[];
  bool loading=true,busy=false,enabled=false,rememberSession=false;
  final transcript=<Map<String,String>>[];
  String? previousQuery;
  String? _pendingGenerationId,_pendingGenerationFingerprint;
  final _studyReuse=StudyReuseM35B();
  AcademicRequestCancellation? _generationCancellation;
  int _draftEpoch=0;
  String _authority=AuthApi.remoteAccessFingerprint;
  void clearGeneration(){_generationCancellation?.cancel();_studyReuse.clear();_draftEpoch++;excerpt.clear();generationQuestion.clear();generated={};_pendingGenerationId=null;_pendingGenerationFingerprint=null;}
  void clearSession(){question.clear();transcript.clear();previousCourse=null;previousQuery=null;answer={};clearGeneration();}
  int? snapshotDays;
  String? course,error,previousCourse;
  String mode='explain',routine='duration';int duration=25;
  int? get days=>AuthApi.hasUnlimitedAcademicUsage?null:AcademicQuotaM24.allowance('insight_history_days',14);
  bool get permitted=>!AuthApi.protectedStudyBlocked&&epoch==AuthApi.sessionGeneration&&AuthApi.hasAcademicIntelligence&&AuthApi.remoteFeatureEnabled('academic_coach');
  void check(){if(!permitted)throw StateError('Academic access changed.');}
  void _accessChanged(){if(!mounted)return;final current=AuthApi.remoteAccessFingerprint;if(current!=_authority||!permitted||!AuthApi.onlineAcademicTools||snapshotDays!=days){_authority=current;setState((){clearSession();enabled=false;memory={};interventions={};savedPlan={};adaptiveEvidence=[];snapshotDays=null;});}}
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);AuthApi.sessionEnded.addListener(_accessChanged);AuthApi.remotePolicyChanges.addListener(_accessChanged);course=widget.initialCourseId;_load();}
  @override void dispose(){_generationCancellation?.cancel();_studyReuse.clear();WidgetsBinding.instance.removeObserver(this);AuthApi.sessionEnded.removeListener(_accessChanged);AuthApi.remotePolicyChanges.removeListener(_accessChanged);transcript.clear();generated.clear();question.dispose();excerpt.dispose();generationQuestion.dispose();super.dispose();}
  @override void didChangeAppLifecycleState(AppLifecycleState state){
    if(!mounted)return;
    if(state==AppLifecycleState.paused||state==AppLifecycleState.hidden||state==AppLifecycleState.detached){setState(clearSession);}
    if(state==AppLifecycleState.resumed&&permitted&&!busy)_load();
  }
  Future<void> _snapshot()async {
    check();final allowedDays=days;await CourseStorage.initialize();await AcademicTaskStorage.initialize();await StudySessionStorage.initialize();await RecallStorage.initialize();await LessonNotesStorage.initialize();
    final p=await AcademicM02Storage.read('practice',epoch),b=await AcademicM02Storage.read('bank',epoch),g=await AcademicM02Storage.read('brain_links',epoch),i=await AcademicM02Storage.read('brain_interventions_r90',epoch);check();
    final now=DateTime.now();final horizon=await AcademicM02Storage.read(AcademicHorizonR103.record,epoch);check();if(allowedDays!=days)throw StateError('Academic access changed.');
    final next=AcademicBrainR89.memory(courses:CourseStorage.getCourses().map((c)=>c.toMap()).toList(),tasks:AcademicTaskStorage.all(),sessions:StudySessionStorage.all(),recall:RecallStorage.all(),attempts:RevisionM02.adaptiveAttempts(p),bank:b,now:now,historyDays:days,notes:LessonNotesStorage.all(),questions:AcademicM02Rules.maps(p['questions']),links:AcademicM02Rules.maps(g['links']));
    // AcademicM02Rules.maps returns copies; retain enriched rows explicitly.
    final enriched=AcademicAssistantR90.withFeedback(next,i,now,days,attempts:RevisionM02.adaptiveAttempts(p),sessions:StudySessionStorage.all(),recall:RecallStorage.all());
    if(!mounted)return;setState((){if(snapshotDays!=days){clearSession();generated={};}memory=enriched;adaptiveEvidence=RevisionM02.adaptiveRows(p,now,days,CourseStorage.getCourses().map((c)=>c.id).toSet());interventions=i;savedPlan=horizon;snapshotDays=days;if(previousCourse!=null&&!AcademicAssistantR90.courses(next).any((r)=>r['course_id']==previousCourse)){transcript.clear();previousQuery=null;answer={};}});
  }
  Future<void> _load()async{
    if(busy||!mounted)return;setState((){busy=true;error=null;clearSession();generated={};enabled=false;});
    try{await _snapshot();if(mounted&&permitted&&AuthApi.onlineAcademicTools){try{final status=await AuthApi.academicGenerationR90();if(mounted&&permitted)setState(()=>enabled=status['enabled']==true);}catch(_){/* Local coach remains available. */}}}
    catch(_){if(mounted)setState((){memory={};interventions={};answer={};generated={};savedPlan={};adaptiveEvidence=[];course=null;previousCourse=null;snapshotDays=null;error='Unable to load current academic evidence. Reopen or refresh.';});}
    finally{if(mounted)setState((){loading=false;busy=false;});}
  }
  Future<void> _run(Future<void> Function() action)async{
    if(busy||!permitted)return;setState((){busy=true;error=null;});
    try{await AuthApi.requireProtectedStudyAccess();check();await action();await AuthApi.requireProtectedStudyAccess();check();}on CampusAuthHttpException catch(e){if(mounted&&permitted)setState((){if(e.code=='core_request_replayed'||e.code=='generation_request_replayed'||e.code=='ai_request_replayed'){_pendingGenerationId=null;_pendingGenerationFingerprint=null;}error=e.message;});}catch(_){if(mounted&&permitted)setState(()=>error='Unable to complete this action. Check current records, access or connectivity and retry.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _ask(String query)async{final requestDraftEpoch=_draftEpoch;setState(()=>answer={});await _snapshot();await AuthApi.requireProtectedStudyAccess();check();if(!mounted||requestDraftEpoch!=_draftEpoch)return;setState((){
    answer=AcademicAssistantR90.answer(query,memory,selectedCourse:course,previousCourse:rememberSession?previousCourse:null,previousQuestion:rememberSession?previousQuery:null,savedPlan:savedPlan,now:DateTime.now(),plus:AuthApi.currentPremiumAccess,historyDays:days);
    previousCourse=answer['course_id'] is String?answer['course_id'] as String:null;
    if(rememberSession&&query.length<=400){previousQuery=answer['context_question'] as String?;transcript.add({'question':query,'answer':answer['message'].toString()});if(transcript.length>10)transcript.removeAt(0);}
  });}
  Future<void> _record(String? id,String status)async{
    final selectedBefore=course;
    await _snapshot();check();if(!mounted)return;
    final old=await AcademicM02Storage.read('brain_interventions_r90',epoch);check();
    final now=DateTime.now();final sessions=StudySessionStorage.all(),recall=RecallStorage.all();final practice=await AcademicM02Storage.read('practice',epoch);check();final attempts=RevisionM02.attempts(practice);
    final Map<String,dynamic> next;
    if(id==null){final target=selectedBefore??(AcademicAssistantR90.courses(memory).isEmpty?null:AcademicAssistantR90.courses(memory).first['course_id']?.toString());if(target==null||!AcademicAssistantR90.courses(memory).any((r)=>r['course_id']==target))throw StateError('Select a course.');next=AcademicAssistantR90.begin(old,target,duration,sessions,now,days,AcademicQuotaM24.operation(),routine:routine,recall:recall,attempts:attempts);}
    else{next=AcademicAssistantR90.feedback(old,id,status,sessions,now,days,recall:recall,attempts:attempts);}
    // Existing account-bound Hive store. No network, grade or reward writes.
    if(!await AcademicM02Storage.replaceIfCurrent('brain_interventions_r90',old,next,epoch,allowAbsent:true)){throw StateError('Refresh intervention state.');}
    check();if(mounted)setState(()=>interventions=next);await AcademicChange056.refresh(generation:epoch,syncCloud:false);check();
  }
  Future<void> _setAdaptive(String? id,bool exclude)async{await _run(()async{final p=await AcademicM02Storage.read('practice',epoch);check();final next=RevisionM02.setAdaptive(p,id,exclude,DateTime.now(),days,CourseStorage.getCourses().map((c)=>c.id).toSet());if(!await AcademicM02Storage.replaceIfCurrent('practice',p,next,epoch,allowAbsent:true))throw StateError('Practice changed; refresh.');check();if(mounted)setState(clearSession);await AcademicChange056.refresh(generation:epoch,syncCloud:false);check();await _snapshot();});}
  Future<void> _discardTrial(String id)async{
    check();final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Remove this coaching trial?'),content:const Text('Remove this preference observation and recalculate suggestions. Saved study sessions and scored questions will not change.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Remove observation'))]));
    if(confirmed!=true||!mounted||!permitted)return;
    await _run(()async{final old=await AcademicM02Storage.read('brain_interventions_r90',epoch);check();final next=AcademicAssistantR90.discardTrial(old,id,DateTime.now(),days);if(!await AcademicM02Storage.replaceIfCurrent('brain_interventions_r90',old,next,epoch,allowAbsent:true))throw StateError('Refresh intervention state.');check();if(mounted)setState((){interventions=next;answer={};});await AcademicChange056.refresh(generation:epoch,syncCloud:false);check();await _snapshot();});
  }
  Future<void> _clearTrials()async{
    check();final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Clear coaching trials?'),content:const Text('This clears the private intervention preferences on this device. Your courses, study sessions, notes and actual progress remain unchanged.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Clear trials'))]));
    if(confirmed!=true||!mounted||!permitted)return;
    await _run(()async{final old=await AcademicM02Storage.read('brain_interventions_r90',epoch);check();if(!await AcademicM02Storage.replaceIfCurrent('brain_interventions_r90',old,{'entries':[]},epoch,allowAbsent:true))throw StateError('Refresh intervention state.');if(mounted&&permitted)setState((){interventions={};answer={};});await AcademicChange056.refresh(generation:epoch,syncCloud:false);check();});
  }
  Future<void> _generate()async{
    check();if(!enabled||!AuthApi.onlineAcademicTools)return;
    final source=excerpt.text.trim(),prompt=generationQuestion.text.trim(),requestedMode=mode,requestDraftEpoch=_draftEpoch;
    if((source.isNotEmpty&&source.length<40)||source.length>2400||prompt.isEmpty||prompt.length>300){setState(()=>error='Enter a question of up to 300 characters; optional permitted reference must be 40–2,400 characters.');return;}
    final consent=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Send this excerpt?'),content:const Text('Only the text and question you entered will be sent to the Campus Walk server for optional local model processing and safety screening. Do not include personal information, confidential materials or text you cannot share. Generated answers may be wrong. Nothing is added to your notes or question bank automatically.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Send once'))]));
    if(consent!=true||!mounted||!permitted)return;
    if(requestDraftEpoch!=_draftEpoch||!AuthApi.onlineAcademicTools)return;
    final fingerprint=jsonEncode({'account':AccountScope.id,'excerpt':source,'question':prompt,'mode':requestedMode});
    if(_pendingGenerationFingerprint!=fingerprint){_pendingGenerationFingerprint=fingerprint;_pendingGenerationId=AuthApi.newIdempotencyKey();}
    final cancellation=AcademicRequestCancellation();_generationCancellation=cancellation;try{await _run(()async{setState(()=>generated={});final result=await AuthApi.academicGenerationR90(excerpt:source,question:prompt,mode:requestedMode,consent:true,idempotencyKey:_pendingGenerationId,reuse:_studyReuse,cancellation:cancellation,beforeSend:(){check();if(!mounted||requestDraftEpoch!=_draftEpoch||excerpt.text.trim()!=source||generationQuestion.text.trim()!=prompt||mode!=requestedMode)throw StateError('Consent or reviewed input changed.');});final access=await AuthApi.academicGenerationR90();check();if(!mounted||requestDraftEpoch!=_draftEpoch||!AuthApi.onlineAcademicTools)return;if(access['eligible']!=true)throw StateError('Academic access changed.');if(result['generated']!=true||result['verified']!=false||result['evidence'] is! String||(source.isEmpty?(result['source_kind']!='general_knowledge'||result['evidence']!=''||result['source_sha256']!=null):((result['evidence'] as String).isEmpty||!source.contains(result['evidence'] as String)||result['source_sha256']!=sha256.convert(utf8.encode(source)).toString())))throw StateError('Invalid source reference.');_pendingGenerationId=null;_pendingGenerationFingerprint=null;setState(()=>generated=result);});}finally{if(identical(_generationCancellation,cancellation))_generationCancellation=null;}
  }
  Future<void> _reportGenerated()async{
    check();if(busy||generated.isEmpty||!AuthApi.onlineAcademicTools)return;
    final draft=Map<String,dynamic>.from(generated),reportEpoch=_draftEpoch;
    final report='AI-generated response report.\nAnswer: ${draft["answer"]}\nPractice: ${draft["practice_question"]??""}';
    final bounded=report.length>1500?report.substring(0,1500):report;
    final consent=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Report AI response'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[const Text('Send this generated text to authorised support reviewers for safety review. The original source excerpt and question are not separately included. Do not submit if the draft contains private information.'),const SizedBox(height:12),SelectableText(bounded)])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Send report'))]));
    if(consent!=true||!mounted||!permitted)return;
    if(reportEpoch!=_draftEpoch||generated.isEmpty||!AuthApi.onlineAcademicTools)return;
    await _run(()async{check();await AuthApi.submitSupportTicket('ai_response',bounded);check();if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('AI response reported for review.')));});
  }
  Future<void> _open(String route)async{
    check();final target=answer['course_id']?.toString();final priorDays=days;await _snapshot();check();if(!mounted)return;if(priorDays!=days)throw StateError('Academic access changed. Ask again.');if(target!=null&&!AcademicAssistantR90.courses(memory).any((r)=>r['course_id']==target))throw StateError('Course changed. Ask again.');final Widget destination=switch(route){'courses'=>const CoursesScreen(),'planner'=>AcademicPlannerScreen(initialCourseId:target),'cgpa'=>const CgpaSimulatorScreen(),'mastery'=>AcademicCoachM02(initialTab:1,initialCourseId:target),'autopilot'=>AcademicCoachM02(initialCourseId:target,confirmAssistantPlan:true),'tomorrow'=>AcademicCoachM02(initialCourseId:target,initialTomorrow:true,confirmAssistantPlan:true),'rescue'=>const AcademicIntelligenceM02(confirmAssistantPlan:true),'catch_up'=>const AcademicIntelligenceM02(openRecovery:true,confirmAssistantPlan:true),_=>throw StateError('Unknown action')};
    await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>destination));if(mounted&&permitted)await _load();
  }
  @override Widget build(BuildContext context)=>RemoteFeatureGateR36(feature:'academic_coach',builder:_body);
  Widget _body(BuildContext context){
    if(!permitted)return Scaffold(appBar:AppBar(title:const Text('Academic Assistant')),body:const StudyAccessM08(message:'Eligible academic access required.'));
    if(!loading&&snapshotDays!=days)return Scaffold(appBar:AppBar(title:const Text('Academic Assistant')),body:Center(child:FilledButton(onPressed:busy?null:_load,child:const Text('Refresh current academic access'))));
    final rows=AcademicAssistantR90.courses(memory);
    final labels={for(final r in rows)r['course_id'].toString():'${r['course_code']} ${r['course_name']}'};
    final recent=AcademicAssistantR90.history(interventions,DateTime.now(),days).where((r)=>labels.containsKey(r['course_id'])).toList();
    final stalePending=AcademicAssistantR90.history(interventions,DateTime.now(),null).where((r)=>r['status']=='pending'&&!recent.any((v)=>v['id']==r['id'])).toList();
    return Scaffold(appBar:AppBar(title:const Text('Academic Assistant'),actions:[IconButton(onPressed:busy?null:_load,tooltip:'Refresh',icon:const Icon(Icons.refresh))],bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:const Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'Academic Assistant',steps:['Ask about your current academic records.','Try a study intervention and give feedback after recording real study.','Optional: submit a permitted excerpt for a generated draft, then verify it.'])))),body:loading?const Center(child:CircularProgressIndicator()):StudyPageM08(children:[
      const StudyHeroM08(title:'A coach that learns with you',subtitle:'Ask about deadlines, priorities and learning progress. Your regular coaching uses private records on this device.',icon:Icons.psychology_outlined,eyebrow:'ACADEMIC BRAIN'),
      if(error!=null)StudyNoticeM08(message:error!,error:true),if(busy)const LinearProgressIndicator(),
      StudyPanelM08(title:'Ask your academic coach',icon:Icons.chat_bubble_outline,children:[
        DropdownButtonFormField<String>(key:ValueKey(course),initialValue:course??'',isExpanded:true,decoration:const InputDecoration(labelText:'Academic context'),items:[const DropdownMenuItem(value:'',child:Text('All current courses')),for(final entry in labels.entries)DropdownMenuItem(value:entry.key,child:Text(entry.value,overflow:TextOverflow.ellipsis)),if(course!=null&&!labels.containsKey(course))DropdownMenuItem(value:course!,child:const Text('Previously selected course unavailable'))],onChanged:busy?null:(v)=>setState((){course=v==''?null:v;clearSession();})),
        Wrap(spacing:6,runSpacing:4,children:[for(final q in ['What should I study tonight?','Why am I falling behind?','Which topics need revision?','What is my nearest deadline?','Show my saved schedule','Can I reach my CGPA goal?']) ActionChip(label:Text(q),onPressed:busy?null:()=>_run(()=>_ask(q)))]),
        const Text('Local calculations: 2+3*4; calculate 0.5*m*v^2 where m=10, v=5; convert 36 km/h to m/s; check dimensions kg*m/s^2 = N. Also: solve 2*x+3=7; solve x^2-5*x+6=0; simplify 3*x+2*x; mean of 1,2,3; sample variance of [1,2,3]; matrix determinant [[1,2],[3,4]]. Plus advanced examples: differentiate x^2 at x=2; integrate x^2 from 0 to 1; calculate m*a where m=2 kg, a=3 m/s^2 in N. Check a claim: verify 2*3; result: 5. Check a proposed root: verify root x=2 in x^2=4. Plus checks compare only explicit calculations, not formula applicability. Numerical estimates, not symbolic proofs. Explicit inputs only; polynomial degree up to 2, 32 statistics values, matrices up to 3×3.'),TextField(controller:question,maxLength:400,enabled:!busy,decoration:const InputDecoration(labelText:'Ask about academic records or calculate')),
        FilledButton.icon(onPressed:busy?null:()=>_run(()=>_ask(question.text)),icon:const Icon(Icons.send),label:const Text('Ask coach')),
        SwitchListTile(title:const Text('Keep local conversation context'),subtitle:const Text('Up to 10 turns in memory; cleared on refresh, access change or course change.'),value:rememberSession,onChanged:busy?null:(v)=>setState((){rememberSession=v;clearSession();})),
        if(transcript.isNotEmpty)Wrap(spacing:8,children:[TextButton(onPressed:busy?null:()=>setState(clearSession),child:const Text('Clear conversation')),TextButton(onPressed:busy?null:()async{check();await Clipboard.setData(ClipboardData(text:jsonEncode(transcript)));},child:const Text('Copy conversation'))]),
        if(answer.isNotEmpty)...[Text('${answer['message']}'),if((answer['route']??'').toString().isNotEmpty)OutlinedButton.icon(onPressed:busy?null:()=>_open(answer['route'].toString()),icon:const Icon(Icons.arrow_forward),label:const Text('Open relevant tool'))],
        const Text('Local structured reasoning, not a general-purpose language model.'),
      ]),
      StudyPanelM08(title:'Learn what works for you',icon:Icons.track_changes,children:[
        const Text('Choose a timed study, active recall or scored practice routine. Record real activity and review the seven-day observation window. Early duration feedback is a preference only; completed comparable trials inform descriptive suggestions, never deadlines or grades.'),
        if(rows.isNotEmpty)...[Text('Course: ${labels[course??rows.first['course_id']]??''}'),Wrap(spacing:8,children:[for(final kind in InterventionLearningR101.routines)ChoiceChip(label:Text(AcademicAssistantR90.routineLabel(kind)),selected:routine==kind,onSelected:busy?null:(_)=>setState(()=>routine=kind))]),if(routine=='duration')Wrap(spacing:8,children:[for(final m in [15,25,40])ChoiceChip(label:Text('$m min'),selected:duration==m,onSelected:busy?null:(_)=>setState(()=>duration=m))]),FilledButton(onPressed:busy?null:()=>_run(()=>_record(null,'pending')),child:const Text('Try this study routine'))],
        for(final r in recent.take(20))...[
          Builder(builder:(_){final outcome=AcademicAssistantR90.outcome(r,StudySessionStorage.all(),DateTime.now());final recorded=r['status']=='pending'?outcome['minutes']:r['observed_minutes'];return ListTile(contentPadding:EdgeInsets.zero,title:Text('${labels[r['course_id']]} · ${AcademicAssistantR90.routineLabel(InterventionLearningR101.routine(r))}${InterventionLearningR101.routine(r)=='duration'?' · ${r['minutes']} min':''}'),subtitle:Text('${r['status']} · ${recorded??0} recorded minutes after starting · ${r['baseline_minutes']??0} min in prior ${r['baseline_days']??7} days${(r['status']=='pending'?outcome['complete']==true:r['observation_complete']==true)?' · observation window ended':''}'));}),
          TextButton(onPressed:busy?null:()=>_discardTrial(r['id'].toString()),child:const Text('Remove incorrect preference observation')),
          if(r['status']=='pending'||(r['observation_complete']==false&&{'helpful','not_helpful'}.contains(r['status'])&&AcademicAssistantR90.outcome(r,StudySessionStorage.all(),DateTime.now())['complete']==true))Wrap(spacing:4,children:[for(final status in ['helpful','not_helpful','skipped']) OutlinedButton(onPressed:busy?null:()=>_run(()=>_record(r['id'].toString(),status)),child:Text(status=='helpful'?'Helped':status=='not_helpful'?'Did not help':'Skip'))]),
        ],
        for(final r in stalePending) TextButton(onPressed:busy?null:()=>_run(()=>_record(r['id'].toString(),'skipped')),child:Text('Close older trial for ${labels[r['course_id']]??'an unavailable course'}')),
        for(final entry in labels.entries)if(AcademicAssistantR90.preferred(interventions,entry.key,DateTime.now(),days)!=null)Text('${entry.value}: ${AcademicAssistantR90.preferred(interventions,entry.key,DateTime.now(),days)} minute blocks preferred from repeated feedback.'),
        for(final entry in labels.entries) ...[for(final result in (AcademicAssistantR90.completedEvidence(interventions,entry.key,DateTime.now(),days)?['summaries'] as List? ?? const []).whereType<Map>()) Text('${entry.value} · ${AcademicAssistantR90.routineLabel(result["routine"] as String)}${result["routine"]=='duration'?' · ${result["minutes"]} min':''}: ${result["helpful"]}/${result["trials"]} completed trials marked helpful; median recorded daily change ${result["median_daily_change"]} min${result["median_daily_action_change"]!=null?' · actions/day change ${result["median_daily_action_change"]}':''}. Descriptive only.')],
        const Text('Observation and feedback indicate preferences, not proof of improved learning or a causal effect.'),
        ExpansionTile(title:const Text('Scored evidence used for recommendations'),children:[const Text('Exclude a recorded attempt from adaptive suggestions without changing its saved score. Showing up to 50 eligible attempts.'),for(final r in adaptiveEvidence.reversed.take(50))ListTile(title:Text('${r['created_at']} · ${r['correct']}/${r['total']}'),subtitle:Text(r['excluded']==true?'Excluded from suggestions':'Included in suggestions'),trailing:TextButton(onPressed:busy?null:()=>_setAdaptive(r['id'] as String,r['excluded']!=true),child:Text(r['excluded']==true?'Include':'Exclude'))),TextButton(onPressed:busy?null:()=>_setAdaptive(null,false),child:const Text('Reset eligible evidence preferences'))]),
        if(interventions.isNotEmpty)TextButton(onPressed:busy?null:_clearTrials,child:const Text('Clear coaching trials on this device')), 
      ]),
      if(enabled&&AuthApi.onlineAcademicTools)StudyPanelM08(title:'Optional generative study helper',icon:Icons.auto_awesome,children:[
        const Text('Verified paid Plus, funded sponsored Plus and valid lifetime accounts have identical access when the local model is accepted. Paste a short excerpt you are allowed to share. The optional local model can draft an explanation or one practice question. Check its quoted evidence and answer yourself.'),
        TextField(controller:excerpt,enabled:!busy,minLines:3,maxLines:5,maxLength:2400,decoration:const InputDecoration(labelText:'Optional permitted source excerpt')),
        TextField(controller:generationQuestion,enabled:!busy,maxLength:300,decoration:const InputDecoration(labelText:'What should it explain or test?')),
        Wrap(spacing:8,children:[for(final m in ['explain','practice'])ChoiceChip(label:Text(m),selected:mode==m,onSelected:busy?null:(_)=>setState((){mode=m;generated={};}))]),
        FilledButton(onPressed:busy?null:_generate,child:const Text('Review and send question')),
        OutlinedButton(onPressed:busy&&_generationCancellation==null?null:()=>setState(clearGeneration),child:Text(busy?'Withdraw consent and cancel':'Clear private AI material')),
        if(generated.isNotEmpty)...[const Text('Generated draft · not independently verified'),if((generated['practice_question']??'').toString().isNotEmpty)Text('Practice question: ${generated['practice_question']}'),Text('${generated['answer']}'),Text('Quoted reference: ${generated['evidence']}'),OutlinedButton.icon(onPressed:busy?null:_reportGenerated,icon:const Icon(Icons.flag_outlined),label:const Text('Report AI response'))],
      ])else const StudyNoticeM08(message:'Optional local generative model is not available. Your record-based coach still works.',icon:Icons.info_outline),
    ]));
  }
}
