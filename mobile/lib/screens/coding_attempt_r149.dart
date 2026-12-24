import 'dart:async';
import 'dart:math';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../services/auth_api.dart';
import '../services/protected_assessment_r152.dart';
import '../widgets/feature_help_m01.dart';

class CodingAttemptR149 extends StatefulWidget {
  final String campaign;
  final Map<String,dynamic> assessment;
  const CodingAttemptR149({super.key, required this.campaign, required this.assessment});
  @override State<CodingAttemptR149> createState()=>_CodingAttemptR149State();
}
class _CodingAttemptR149State extends State<CodingAttemptR149> with WidgetsBindingObserver{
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

  final source=TextEditingController();
  final watch=Stopwatch()..start();
  late final List<TextEditingController> outputs;
  late final int seconds;
  Timer? timer;
  bool busy=false;
  String? error;
  bool get accessible=>epoch==AuthApi.sessionGeneration&&AuthApi.canOpenCwic('connect/');
  int get remaining=>(seconds-watch.elapsed.inSeconds).clamp(0,7200).toInt();
  @override void initState(){super.initState();if(strict)WidgetsBinding.instance.addObserver(this);secureScreen();outputs=[for(final _ in widget.assessment['outputs'] as List)TextEditingController()];seconds=DateTime.parse(widget.assessment['deadline'] as String).difference(DateTime.parse(widget.assessment['server_now'] as String)).inSeconds;timer=Timer.periodic(const Duration(seconds:1),(_){if(mounted)setState((){});});}
  @override void dispose(){if(strict)WidgetsBinding.instance.removeObserver(this);timer?.cancel();if(strict)unawaited(ProtectedAssessmentR152.release(lease));source.dispose();for(final c in outputs) {
    c.dispose();
  }super.dispose();}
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
    if(busy||!accessible||remaining<=0)return;
    if(source.text.trim().isEmpty||utf8.encode(source.text).length>8192||outputs.any((c)=>utf8.encode(c.text).length>512)){setState(()=>error='Source must be nonempty and at most 8 KiB; each output at most 512 UTF-8 bytes.');return;}
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Submit final coding attempt?'),content:const Text('Your work will be recorded for independent human review. The server deadline controls.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Submit'))]));
    if(!mounted||confirmed!=true||!accessible||busy||remaining<=0)return;
    setState(()=>busy=true);
    try{await AuthApi.ensureOnline();if(!mounted||!accessible)return;final result=await AuthApi.sponsoredChallengesR70({'action':'coding_submit','id':widget.campaign,'attempt':widget.assessment['attempt'],'source':source.text,'answers':[for(final c in outputs)c.text]});if(mounted&&accessible&&result['submitted']==true)Navigator.pop(context,true);}
    catch(e){if(mounted&&accessible)setState(()=>error=AuthApi.verificationMessage(e));}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Widget protectedEditor(Widget editor){
    if(!strict||widget.assessment['clipboard_allowed']==true)return editor;
    void blocked(String kind){if(!accessible||remaining<=0||_advisoryCount>=32)return;final now=_advisoryClock.elapsedMilliseconds;if(now-_lastAdvisory<1500)return;_lastAdvisory=now;_advisoryCount++;unawaited(_reportAdvisory(kind));}
    return CallbackShortcuts(bindings:{
      const SingleActivator(LogicalKeyboardKey.keyV,control:true):()=>blocked('paste_attempt'),
      const SingleActivator(LogicalKeyboardKey.keyV,meta:true):()=>blocked('paste_attempt'),
      const SingleActivator(LogicalKeyboardKey.keyC,control:true):()=>blocked('copy_attempt'),
      const SingleActivator(LogicalKeyboardKey.keyC,meta:true):()=>blocked('copy_attempt'),
      const SingleActivator(LogicalKeyboardKey.keyX,control:true):()=>blocked('copy_attempt'),
      const SingleActivator(LogicalKeyboardKey.keyX,meta:true):()=>blocked('copy_attempt'),
      const SingleActivator(LogicalKeyboardKey.insert,shift:true):()=>blocked('paste_attempt'),
    },child:editor);
  }
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Coding assessment')),body:strict&&(!secureReady||(ProtectedAssessmentR152.supported&&!secureAvailable))?Center(child:Text(!secureReady?'Preparing protected assessment…':'Secure screen unavailable. Reopen the original attempt or contact the organizer.')):!accessible?const Center(child:Text('Account changed. Reopen Sponsored Challenges.')):ListView(padding:const EdgeInsets.all(16),children:[const Align(alignment:Alignment.centerRight,child:FeatureHelpM01(feature:'Coding assessment',steps:['Read the task and rubric. The server timer cannot be reset.','Write or paste source text; no code is executed here.','Submit final work before the deadline. Independent judges review the rubric.'])),Text('Approximate time remaining: ${remaining~/60}m ${remaining%60}s'),if(strict&&!secureAvailable)const Text('Screen capture protection unavailable on this device; independent verification still required.'),if(widget.assessment['protected']==true)Text('Protected round · Trace ${widget.assessment['watermark']} · No outside assistance. Independent verification required.'),Text('Language: ${widget.assessment['language']}'),Text('${widget.assessment['prompt']}',style:Theme.of(context).textTheme.titleLarge),for(final r in widget.assessment['rubric'] as List)Text('${r['label']} · ${r['points']} points'),const SizedBox(height:12),protectedEditor(TextField(enableInteractiveSelection:!strict||widget.assessment['clipboard_allowed']==true,contextMenuBuilder:strict&&widget.assessment['clipboard_allowed']!=true?(context,state)=>const SizedBox.shrink():null,controller:source,enabled:!busy&&remaining>0,maxLength:8192,minLines:8,maxLines:18,autocorrect:false,enableSuggestions:false,decoration:const InputDecoration(labelText:'Source code (8 KiB UTF-8 maximum)',border:OutlineInputBorder()))),for(final e in (widget.assessment['outputs'] as List).asMap().entries)...[Text('${e.value['prompt']} · ${e.value['points']} points'),protectedEditor(TextField(enableInteractiveSelection:!strict||widget.assessment['clipboard_allowed']==true,contextMenuBuilder:strict&&widget.assessment['clipboard_allowed']!=true?(context,state)=>const SizedBox.shrink():null,controller:outputs[e.key],enabled:!busy&&remaining>0,maxLength:512,maxLines:3,autocorrect:false,decoration:const InputDecoration(labelText:'Exact output')))],if(error!=null)Text(error!),FilledButton(onPressed:busy||remaining<=0?null:submit,child:const Text('Submit final coding attempt')),const Text('Unsent source is not saved if you close this screen. Do not include passwords or other private data.')]));
}
