import 'academic_allowances_m24.dart';
import '../widgets/remote_feature_gate_r36.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../services/growth_m03.dart';
import '../services/auth_api.dart';
import '../services/academic_m02_rules.dart';
import '../services/course_storage.dart';
import '../services/lecture_storage.dart';
import '../services/study_mission_storage.dart';
import '../services/study_session_storage.dart';
import '../services/recall_storage.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';
import 'academic_intelligence_m02.dart';
import 'server_growth_m03_screen.dart';

class GrowthM03Screen extends StatefulWidget{
  const GrowthM03Screen({super.key});
  @override State<GrowthM03Screen> createState()=>_GrowthM03ScreenState();
}
class _GrowthM03ScreenState extends State<GrowthM03Screen>{
  final epoch=AuthApi.sessionGeneration;bool busy=false,loaded=false;String? error;
  Map<String,dynamic> state={};List<Map<String,dynamic>> study=[],recall=[];String nextAction='';
  Map<String,dynamic> accountChallenges={};
  bool get allowed=>epoch==AuthApi.sessionGeneration&&AuthApi.hasUsableAccess;
  @override void initState(){super.initState();_run(_load);}
  Future<void> _run(Future<void> Function() action)async{
    if(busy||!allowed)return;setState((){busy=true;error=null;});
    try{GrowthM03.check(epoch);await action();GrowthM03.check(epoch);if(mounted)setState((){});}catch(e){if(mounted){setState(()=>error=e.toString());if(e is CampusAuthHttpException&&e.code=='free_quota_exhausted')showAcademicAllowanceNotice(context,e);}}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _load()async{
    await StudyMissionStorage.initialize();await CourseStorage.initialize();await LectureStorage.initialize();
    final s=await GrowthM03.read(epoch);GrowthM03.check(epoch);if(!mounted)return;
    state=s;study=StudySessionStorage.all();recall=RecallStorage.all();
    if(AuthApi.onlineSessionVerified){try{await _reconcile();}catch(_){/* Keep the existing local history when offline. */}}
    nextAction=GrowthM03.nextAction(courses:CourseStorage.getCourses().length,lectures:LectureStorage.getLectures().length,learningDays:StudyMissionStorage.learningDays(),now:DateTime.now());loaded=true;
  }
  Future<void> _reconcile()async{
    final starts=<String,String>{};
    for(final key in GrowthM03.challenges.keys){final date=DateTime.tryParse('${state[key]??''}');if(date!=null)starts[key]=AcademicM02Rules.day(date);}
    final result=await AuthApi.reconcilePersonalChallenges(starts);GrowthM03.check(epoch);
    final rows=Map<String,dynamic>.from(result['challenges'] as Map);
    final next=Map<String,dynamic>.from(state);
    for(final entry in rows.entries){
      final row=entry.value;
      if(row is! Map||!{'active','closed'}.contains(row['status']))continue;
      final began=DateTime.tryParse('${row['created_at']}')?.toUtc().add(const Duration(hours:1));
      if(began!=null)next[entry.key]=AcademicM02Rules.day(began);
    }
    await GrowthM03.save(next,epoch);GrowthM03.check(epoch);
    state=next;accountChallenges=rows;
    final now=DateTime.now();
    for(final entry in rows.entries){
      final row=entry.value;final date=DateTime.tryParse('${next[entry.key]??''}');
      if(row is! Map||row['status']!='active'||date==null)continue;
      final p=GrowthM03.progress(entry.key,date,now,study,recall);
      if(p['ended']==1||p['value']!>=p['target']!){
        await AuthApi.academicActiveSlot('active_challenges',entry.key,release:true);GrowthM03.check(epoch);
        accountChallenges[entry.key]={...Map<String,dynamic>.from(row),'status':'closed'};
      }
    }
  }
  Future<void> _start(String id)async{
    if(state[id]!=null)throw StateError('Challenge already started');
    final now=DateTime.now();
    await _reconcile();GrowthM03.check(epoch);
    if(state[id]!=null)throw StateError('Challenge already started on your account.');
    for(final key in GrowthM03.challenges.keys){
      final start=DateTime.tryParse('${state[key]??''}');if(start==null)continue;
      final row=accountChallenges[key];
      final p=GrowthM03.progress(key,start,now,study,recall);
      if(row is Map&&row['status']=='active'&&(p['ended']==1||p['value']!>=p['target']!)){
        await AuthApi.academicActiveSlot('active_challenges',key,release:true);GrowthM03.check(epoch);
      }
    }
    final reserved=await AuthApi.academicActiveSlot('active_challenges',id);GrowthM03.check(epoch);
    if(reserved['closed']==true)throw StateError('This challenge has already closed on your account.');
    final began=DateTime.parse(reserved['created_at'] as String).toUtc().add(const Duration(hours:1));
    final s={...state,id:AcademicM02Rules.day(began)};await GrowthM03.save(s,epoch);if(mounted)state=s;
    await _reconcile();
  }
  String _clock(int m)=>'${(m~/60).toString().padLeft(2,'0')}:${(m%60).toString().padLeft(2,'0')}';
  Future<void> _shareTimetable()async{
    GrowthM03.check(epoch);final courses={for(final c in CourseStorage.getCourses())c.id:c.code};
    final lectures=LectureStorage.getLectures();if(lectures.isEmpty)throw StateError('No lectures yet');
    const days=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
    final text='Campus Walk — weekly timetable\n${lectures.where((l)=>l.day>=1&&l.day<=7).map((l)=>'${days[l.day-1]} ${_clock(l.startMinute)}–${_clock(l.endMinute)} ${courses[l.courseId]??l.manualCourseCode}').join('\n')}';
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Preview timetable before sharing'),content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[const SizedBox.shrink(),SelectableText(text)])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Copy timetable'))]));
    if(confirmed==true){GrowthM03.check(epoch);await Clipboard.setData(ClipboardData(text:text));if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Timetable copied. Choose where to share it.')));}
  }
  Widget _challenge(String id){
    final spec=GrowthM03.challenges[id]!;final start=DateTime.tryParse('${state[id]??''}');final p=start==null?null:GrowthM03.progress(id,start,DateTime.now(),study,recall);
    return StudyPanelM08(title:spec.$3,icon:id=='hours'?Icons.timer_outlined:Icons.flag_outlined,children:[const SizedBox.shrink(),if(p==null)FilledButton(onPressed:busy?null:()=>_run(()=>_start(id)),child:const Text('Start'))else...[StudyProgressM08(value:p['value']!,target:p['target']!,label:id=='hours'?'${p['value']} / ${p['target']} minutes':'${p['value']} / ${p['target']} qualifying days'),Text(p['value']!>=p['target']!?'Personal goal achieved':p['ended']==1?'Challenge window ended':accountChallenges[id] is Map&&accountChallenges[id]['status']!='active'?'Historical record · not an active slot':'In progress')]]);
  }
  @override Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'challenges',builder:_buildContent);
  Widget _buildContent(BuildContext context)=>Scaffold(appBar:AppBar(title: const Text('Growth & study challenges'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: 'Study challenge access', steps: ['Sign in to your Campus Walk account.', 'Choose a study challenge and review its goal.', 'Record your study activity and track progress.'])))),body:!allowed?const StudyAccessM08(message:'Sign in to use your study space.'):StudyPageM08(children:[
    const StudyHeroM08(title:'Build your study momentum',subtitle:'Small daily commitments add up. Choose a personal challenge and track real study activity.',icon:Icons.flag_outlined,eyebrow:'STUDY CHALLENGES',tone:StudyToneM08.secondary),
    const SizedBox.shrink(),
    const SizedBox.shrink(),
    OutlinedButton(onPressed:busy?null:()async{if(!allowed)return;await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const ServerGrowthM03Screen()));},child:const Text('Open online study goals')),
    if(busy)const LinearProgressIndicator(),if(error!=null)StudyNoticeM08(message:error!,error:true),if(loaded)...[StudyNoticeM08(message:nextAction,icon:Icons.lightbulb_outline),const SizedBox(height:12),const Text('Personal challenges use local evidence. No cash or Plus grant is issued. They are not institutional scores, referral earnings or reward eligibility.'),for(final id in GrowthM03.challenges.keys)_challenge(id),const SizedBox.shrink(),OutlinedButton(onPressed:busy?null:()=>_run(_shareTimetable),child:const Text('Preview and copy timetable')),if(AuthApi.hasAcademicIntelligence)OutlinedButton(onPressed:busy?null:()async{if(!allowed)return;await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>const AcademicIntelligenceM02()));if(mounted)await _run(_load);},child:const Text('Open Academic Intelligence'))],OutlinedButton(onPressed:busy?null:()=>_run(_load),child:const Text('Refresh progress'))]));
}
