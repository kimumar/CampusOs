import 'dart:async';
import 'dart:math';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/protected_assessment_r152.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/feature_help_m01.dart';

/// Server-authoritative assessment. Countdown is advisory; no offline scoring.
class ChampionshipAttemptR101 extends StatefulWidget {
  const ChampionshipAttemptR101({super.key,required this.campaign,required this.assessment});
  final String campaign;
  final Map<String,dynamic> assessment;
  @override State<ChampionshipAttemptR101> createState()=>_ChampionshipAttemptR101State();
}
class _ChampionshipAttemptR101State extends State<ChampionshipAttemptR101> with WidgetsBindingObserver{
  final epoch=AuthApi.sessionGeneration;
  bool secureReady=false;bool secureAvailable=false;
  bool get strict=>widget.assessment['protected']==true;
  final lease=ProtectedAssessmentR152.newLease();
  Future<void> secureScreen() async {
    if(!strict)return;
    final available=await ProtectedAssessmentR152.acquire(lease);
    if(!mounted){await ProtectedAssessmentR152.release(lease);return;}
    setState((){secureReady=true;secureAvailable=available;});
  }

  final answers=<String,int>{};Map<String,int?>? submittedAnswers;
  late Map<String,dynamic> current;
  bool get protected=>current['protected']==true;Timer? timer;bool sending=false;String? error;
  late final DateTime deadline=DateTime.parse(widget.assessment['deadline'].toString());
  late final DateTime serverNow=DateTime.parse(widget.assessment['server_now'].toString());
  final elapsed=Stopwatch()..start();
  List<Map> get questions=>(current['questions'] as List).whereType<Map>().toList();
  int get remaining=>(deadline.difference(serverNow)-elapsed.elapsed).inSeconds.clamp(0,7200).toInt();
  bool get accessible=>epoch==AuthApi.sessionGeneration&&AuthApi.canOpenCwic('connect/');
  @override void initState(){super.initState();if(strict)WidgetsBinding.instance.addObserver(this);secureScreen();current=Map<String,dynamic>.from(widget.assessment);timer=Timer.periodic(const Duration(seconds:1),(_){if(mounted)setState((){});});}
  @override void dispose(){if(strict)WidgetsBinding.instance.removeObserver(this);timer?.cancel();if(strict)unawaited(ProtectedAssessmentR152.release(lease));super.dispose();}
  int _advisoryCount=0;
  final _advisoryClock=Stopwatch()..start();
  int _lastAdvisory=-2000;
  @override void didChangeAppLifecycleState(AppLifecycleState state){
    if(!strict||!mounted||!accessible||remaining<=0||_advisoryCount>=32)return;
    if(state!=AppLifecycleState.paused&&state!=AppLifecycleState.resumed)return;
    final now=_advisoryClock.elapsedMilliseconds;
    if(now-_lastAdvisory<1500)return;
    _lastAdvisory=now;_advisoryCount++;
    unawaited(_reportAdvisory(state==AppLifecycleState.paused?'background':'resume'));
  }
  Future<void> _reportAdvisory(String kind) async {
    try{
      if(!accessible)return;
      final random=Random.secure();
      final id=List.generate(16,(_)=>random.nextInt(256).toRadixString(16).padLeft(2,'0')).join();
      await AuthApi.sponsoredChallengesR70({'action':'integrity_event','id':widget.campaign,'attempt':widget.assessment['attempt'],'event':kind,'event_id':id});
    }catch(_){/* Advisory signals are best effort, never a submission gate. */}
  }
  Future<void> submit() async {
    if(sending||!accessible||(remaining==0&&submittedAnswers==null))return;
    if(submittedAnswers==null){
    final confirm=await showDialog<bool>(context:context,builder:(c)=>AlertDialog(title:Text(protected?'Commit current answer?':'Submit final answers?'),content:Text(protected?'You cannot return to this question after committing. Skipped questions score zero.':'${answers.length} of ${questions.length} answered. Unanswered questions receive zero points. This attempt cannot be edited after submission.'),actions:[TextButton(onPressed:()=>Navigator.pop(c,false),child:const Text('Keep reviewing')),FilledButton(onPressed:()=>Navigator.pop(c,true),child:const Text('Submit'))]));
    if(confirm!=true||!mounted||remaining==0||!accessible||sending)return;
    // Freeze the exact payload for retries; a lost acknowledgement is not a new attempt.
    submittedAnswers=protected?Map<String,int?>.unmodifiable({questions.single['id'].toString():answers[questions.single['id'].toString()]}):Map<String,int>.unmodifiable(answers);
    }
    if(!mounted||!accessible||sending)return;
    setState((){sending=true;error=null;});
    try{await AuthApi.ensureOnline();if(!mounted||!accessible)return;final result=await AuthApi.sponsoredChallengesR70({'action':'timed_submit','id':widget.campaign,'attempt':widget.assessment['attempt'],'answers':submittedAnswers!});if(!mounted||!accessible)return;if(result['submitted']==true){Navigator.pop(context,true);}else if(protected&&result['assessment'] is Map){final next=Map<String,dynamic>.from(result['assessment'] as Map);if(next['attempt']!=current['attempt']||next['deadline']!=current['deadline']||next['protected']!=true)throw StateError('Attempt binding changed');setState((){current=next;answers.clear();submittedAnswers=null;});}else{throw StateError('Assessment was not acknowledged');}}
    catch(e){if(mounted&&accessible)setState(()=>error=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>sending=false);}
  }
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Timed assessment'),bottom:PreferredSize(preferredSize:const Size.fromHeight(5),child:LinearProgressIndicator(value:protected?(current['index'] as num)/(current['total'] as num):questions.isEmpty?0:answers.length/questions.length,semanticsLabel:'Questions answered'))),body:strict&&(!secureReady||(ProtectedAssessmentR152.supported&&!secureAvailable))?Center(child:Text(!secureReady?'Preparing protected assessment…':'Secure screen unavailable. Reopen the original attempt or contact the organizer.')):!accessible?const StudyAccessM08(message:'Your session or competition access changed.'):StudyPageM08(children:[
    StudyHeroM08(title:'${remaining~/60}:${(remaining%60).toString().padLeft(2,'0')} remaining',subtitle:protected?'Protected question ${(current['index'] as int)+1} of ${current['total']} · Trace ${current['watermark']}. No outside assistance; committed answers cannot change.':'${answers.length} of ${questions.length} answered. The server enforces the deadline. No outside assistance is permitted.',icon:Icons.timer_outlined,eyebrow:'COMPETITION ASSESSMENT'),
    const Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'Timed assessment',steps:['Select one answer for each question.','Review and submit before the server deadline.','Do not use outside assistance. Results appear after the competition closes.'])),
    if(strict&&!secureAvailable)const StudyNoticeM08(message:'Screen capture protection is unavailable on this device. No outside assistance; independent verification remains required.'),
    if(remaining==0)StudyNoticeM08(message:submittedAnswers==null?'The displayed assessment time has ended. Return to the competition to check your submission status.':'Time ended. You may retry the unchanged submission to recover a lost acknowledgement. The server will not accept new late answers.',error:true),
    if(error!=null)StudyNoticeM08(message:error!,error:true),if(sending)const LinearProgressIndicator(),
    for(final item in questions.asMap().entries)StudyPanelM08(title:'Question ${protected?(current['index'] as int)+1:item.key+1} · ${item.value['points']} points',icon:Icons.quiz_outlined,children:[Text('${item.value['prompt']}'),for(final option in (item.value['options'] as List).whereType<Map>().toList().asMap().entries)StudyAnswerM08(index:option.key,label:'${option.value['text']}',selected:answers[item.value['id'].toString()]==option.value['id'],onPressed:remaining==0||sending||submittedAnswers!=null?null:()=>setState(()=>answers[item.value['id'].toString()]=option.value['id'] as int))]),
    FilledButton.icon(onPressed:sending||(remaining==0&&submittedAnswers==null)?null:submit,icon:const Icon(Icons.check_circle_outline),label:Text(submittedAnswers==null?(protected?'Commit and continue':'Review and submit'):'Retry unchanged submission')),
  ]));
}
