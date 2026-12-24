import '../widgets/remote_feature_gate_r36.dart';
import 'package:flutter/material.dart';
import '../services/auth_api.dart';
import '../services/academic_m02_rules.dart';
import '../widgets/feature_help_m01.dart';
import '../widgets/study_visual_m08.dart';

/// Server-managed personal goals. No verified-learning or financial claim.
class ServerGrowthM03Screen extends StatefulWidget {
  const ServerGrowthM03Screen({super.key});
  @override State<ServerGrowthM03Screen> createState()=>_ServerGrowthM03ScreenState();
}
class _ServerGrowthM03ScreenState extends State<ServerGrowthM03Screen> {
  final epoch=AuthApi.sessionGeneration;
  Map<String,dynamic> data={};
  bool busy=false;
  String? error;
  bool get allowed=>epoch==AuthApi.sessionGeneration&&AuthApi.hasUsableAccess;
  static const titles={'consistency':'7-day consistency','comeback':'30-day comeback','hours':'100-hour challenge'};
  static const prompts={'first_focus':'Join a goal and start a 25-minute focus block.','return_focus':'A short study block is a useful way to resume your routine.','continue_focus':'Keep your routine: plan your next manageable study block.'};
  @override void initState(){super.initState();_run();}
  Future<void> _run([Map<String,dynamic>? action]) async {
    if(!mounted||busy||!allowed)return;
    setState((){busy=true;error=null;});
    try{
      final result=await AuthApi.serverGrowthM03(action);
      if(mounted&&allowed)setState(()=>data=result);
    }catch(_){if(mounted&&allowed)setState(()=>error='Could not complete this request. Refresh and check your connection or the focus completion time.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Widget _goal(String kind){
    final rows=AcademicM02Rules.maps(data['goals']).where((x)=>x['kind']==kind).toList();
    final row=rows.isEmpty?null:rows.first;
    return StudyPanelM08(title:titles[kind]!,icon:kind=='hours'?Icons.timer_outlined:Icons.flag_outlined,children:[
      const SizedBox.shrink(),
      if(row==null||row['ended']==true)FilledButton(onPressed:busy?null:()=>_run({'action':'enroll','kind':kind}),child:Text(row==null?'Join goal':'Start new cycle')),
      if(row!=null)...[if(row['evidence_reviewed']==true)const Text('Independent supporting evidence reviewed. No reward authorized.'),Text('Goal ID: ${row['id']}'),StudyProgressM08(value:row['value'] as num,target:row['target'] as num,label:'${row['value']} / ${row['target']} ${row['unit']}'),Text('${row['start']} – ${row['end']} · ${row['achieved']==true?'Personal goal achieved':row['ended']==true?'Ended':'Active'}')],
    ]);
  }
  @override Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'challenges',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    final raw=data['active_focus'];final active=raw is Map?Map<String,dynamic>.from(raw):null;
    final ready=active==null?null:DateTime.tryParse('${active['ready_at']}')?.toLocal();
    return Scaffold(appBar:AppBar(title: const Text('Online study goals'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: 'Online study goals access', steps: ['Sign in and verify your email.', 'Connect to Campus Walk and choose an available challenge.', 'Record study activity and review progress.'])))),body:!allowed?const StudyAccessM08(message:'Verified account required.'):StudyPageM08(children:[
      const StudyHeroM08(title:'Focus with intention',subtitle:'Join a goal and keep your server-timed study progress across devices.',icon:Icons.timer_outlined,eyebrow:'ONLINE STUDY GOALS',tone:StudyToneM08.tertiary),
      const SizedBox.shrink(),
      const Text('Online focus time is server-timestamped, but is not proof that you studied. Offline personal challenges remain separate. No cash, Plus grant or certificate is issued.'),
      if(busy)const LinearProgressIndicator(),if(error!=null)StudyNoticeM08(message:error!,error:true),
      OutlinedButton(onPressed:busy?null:()=>_run(),child:const Text('Refresh online progress')),
      if(data.isNotEmpty)...[
        for(final kind in titles.keys)_goal(kind),
        const SizedBox.shrink(),
        if(active==null)FilledButton(onPressed:busy?null:()=>_run({'action':'start_focus'}),child:const Text('Start 25-minute focus'))else...[StudyNoticeM08(message:ready==null?'Focus active':'Finish after $ready',icon:Icons.timer_outlined),FilledButton(onPressed:busy?null:()=>_run({'action':'finish_focus','id':active['id']}),child:const Text('Finish focus block')),OutlinedButton(onPressed:busy?null:()=>_run({'action':'cancel_focus','id':active['id']}),child:const Text('Cancel focus block'))],
        const SizedBox.shrink(),
        SwitchListTile(title:const Text('Personalized in-app suggestions'),value:data['opted_in']==true,onChanged:busy?null:(v)=>_run({'action':'consent','opted_in':v})),
        if(data['opted_in']==true&&prompts.containsKey(data['prompt']))Text(prompts[data['prompt']]!),
        const SizedBox.shrink(),
        for(final c in AcademicM02Rules.maps(data['campaigns']))Card(child:ListTile(title:Text('${c['title']}'),subtitle:Text('${c['role']} · ${c['state']}'),trailing:c['can_accept']==true?TextButton(onPressed:busy?null:()=>_run({'action':'accept_campaign','id':c['id']}),child:const Text('Accept')):c['state']=='active'||c['state']=='pending'?TextButton(onPressed:busy?null:()=>_run({'action':'leave_campaign','id':c['id']}),child:const Text('Leave')):null)),
        const SizedBox.shrink(),
        for(final r in AcademicM02Rules.maps(data['history']).take(30))ListTile(title:Text(titles[r['kind']]??'Study goal'),subtitle:Text('${r['start_day']} – ${r['end_day']}')),
      ],
    ]));
  }
}
