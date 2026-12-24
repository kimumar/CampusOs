import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import 'dart:async';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/study_session_storage.dart';
import '../services/academic_change056.dart';

/// Countdown uses server time + monotonic elapsed time, without polling while studying.
/// Only time spent on the foreground focus screen during the session is recorded.
class CircleFocus054 extends StatefulWidget {
  const CircleFocus054({super.key,required this.path,required this.sessionId});
  final String path; final int sessionId;
  @override State<CircleFocus054> createState()=>_CircleFocus054State();
}
class _CircleFocus054State extends State<CircleFocus054> with WidgetsBindingObserver {
  final account=AuthApi.account?['id']?.toString();
  final epoch=AuthApi.sessionGeneration;
  final clock=Stopwatch();
  DateTime? server,start,end,previous;
  Duration studied=Duration.zero;
  Timer? tick;
  String title='Study circle focus';
  String? error;
  bool foreground=true,busy=false,saved=false;
  bool get same=>epoch==AuthApi.sessionGeneration&&account!=null&&account==AuthApi.account?['id']?.toString();
  DateTime? get now=>server?.add(clock.elapsed);
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);load();}
  Future<void> load() async {
    if(busy||!same)return;setState((){busy=true;error=null;});
    try{
      final data=await AuthApi.cwic('${widget.path}${widget.sessionId}/');
      final s=DateTime.parse(data['starts_at'] as String).toUtc(),e=DateTime.parse(data['ends_at'] as String).toUtc(),n=DateTime.parse(data['server_time'] as String).toUtc();
      if(!e.isAfter(s)||e.difference(s)>const Duration(hours:3))throw const FormatException('Invalid session');
      if(!mounted||!same)return;
      title=(data['title']??title).toString();server=n;start=s;end=e;clock..reset()..start();previous=now;tick?.cancel();tick=Timer.periodic(const Duration(seconds:1),(_)=>advance());
    }catch(_){if(mounted)setState(()=>error='Unable to authorize study session. Reconnect and retry.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  void advance(){
    final n=now,p=previous,s=start,e=end;
    if(n==null||p==null||s==null||e==null)return;
    if(foreground&&same&&AuthApi.canOpenCwic(widget.path)){final a=p.isAfter(s)?p:s,b=n.isBefore(e)?n:e;if(b.isAfter(a))studied+=b.difference(a);}
    previous=n;if(mounted)setState((){});
  }
  @override void didChangeAppLifecycleState(AppLifecycleState state){
    advance();foreground=state==AppLifecycleState.resumed;previous=now;
  }
  Future<void> finish() async {
    if(busy||saved||!same||end==null||now==null||now!.isBefore(end!))return;
    advance();setState(()=>busy=true);
    try{
      await AuthApi.cwic('${widget.path}${widget.sessionId}/complete/',method:'POST',data:{});
      if(!mounted||!same)return;
      await StudySessionStorage.initialize();if(!mounted||!same)return;
      final id='circle-session-${widget.sessionId}';
      if(!StudySessionStorage.all().any((r)=>r['id']==id))await StudySessionStorage.record(id:id,missionId:'',topic:title,timedMinutes:studied.inMinutes);
      if(!same)return;await AcademicChange056.refresh(generation:epoch,syncCloud:false);
      if(mounted&&same)setState(()=>saved=true);
    }catch(_){if(mounted)setState(()=>error='Unable to confirm completion. Retry when connected.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  String duration(Duration d){final seconds=d.inSeconds.clamp(0,10800);return '${(seconds~/60).toString().padLeft(2,'0')}:${(seconds%60).toString().padLeft(2,'0')}';}
  @override void dispose(){tick?.cancel();clock.stop();WidgetsBinding.instance.removeObserver(this);super.dispose();}
  @override Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'circles',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    final n=now,s=start,e=end;final ready=n!=null&&s!=null&&e!=null;
    final waiting=n!=null&&s!=null&&n.isBefore(s);final ended=n!=null&&e!=null&&!n.isBefore(e);
    final left=n!=null&&s!=null&&e!=null?(waiting?s.difference(n):e.difference(n)):Duration.zero;
    return Scaffold(appBar:AppBar(title:Text(title),bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: Align(alignment: Alignment.centerRight, child: const FeatureHelpM01(feature: "Collaborative focus", steps: ["Join the authorized study circle.", "Choose the available focus-session action.", "Follow the session timer and finish when done."])))),body:StudyPageM08(children:[
const StudyHeroM08(title:'Focus together',subtitle:'Stay with your study group and track your own foreground session.',icon:Icons.groups_outlined,eyebrow:'COLLABORATIVE FOCUS'),const SizedBox(height:12),

      if(error!=null)Text(error!),if(busy)const LinearProgressIndicator(),
      if(ready)...[Text(waiting?'Starts in':ended?'Session ended':'Focus time remaining',textAlign:TextAlign.center),Text(duration(left),textAlign:TextAlign.center,style:Theme.of(context).textTheme.displayLarge),Text('Foreground study: ${duration(studied)}',textAlign:TextAlign.center),const Text('Your device runs the timer locally. Recorded time reflects foreground activity, not proof of learning. Completing requires a fresh authorization check.'),FilledButton(onPressed:ended&&!busy&&!saved?finish:null,child:Text(saved?'Saved to study history':'Confirm completion'))]else if(!busy)OutlinedButton(onPressed:load,child:const Text('Retry')),
    ]));
  }
}
