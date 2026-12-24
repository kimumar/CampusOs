import 'package:flutter/material.dart';
import '../widgets/feature_help_m01.dart';
import '../services/auth_api.dart';
import '../services/account_scope.dart';

/// Online, private case workflow. No academic inference or local transcript archive.
class SupportChatR182 extends StatefulWidget {
  const SupportChatR182({super.key});
  @override State<SupportChatR182> createState()=>_SupportChatR182State();
}
class _SupportChatR182State extends State<SupportChatR182> with WidgetsBindingObserver {
  static const topics={'feature_help':'Feature help','subscription':'Subscription','billing':'Payment','gigs_access':'Gigs access','opportunities_access':'Opportunities access','commissions':'Commission status','cgpa_help':'CGPA help','device_recovery':'Device recovery','ai_availability':'Campus AI availability','withdrawal':'Withdrawal','referrals':'Referrals','class_membership':'Class membership','bug':'Report a problem','privacy':'Privacy and account','other':'Other'};
  final session=AuthApi.sessionGeneration, scope=AccountScope.generation;
  final input=TextEditingController();
  List<Map<String,dynamic>> cases=[];
  Map<String,dynamic>? thread;
  int? next;
  String topic='feature_help';
  String? error,requestId,fingerprint;
  bool busy=false,hidden=false;
  int revision=0;
  bool get active=>mounted&&!hidden&&session==AuthApi.sessionGeneration&&scope==AccountScope.generation&&AccountScope.active;
  void check(int r){if(!active||r!=revision)throw StateError('Support account changed.');}
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);AuthApi.sessionEnded.addListener(_lock);WidgetsBinding.instance.addPostFrameCallback((_){if(active)_run(_load);});}
  void _lock(){revision++;if(mounted)setState((){cases=[];thread=null;next=null;requestId=null;fingerprint=null;input.clear();});}
  @override void didChangeAppLifecycleState(AppLifecycleState state){if(state==AppLifecycleState.resumed){hidden=false;if(active)_run(_load);}else if(state==AppLifecycleState.paused||state==AppLifecycleState.hidden||state==AppLifecycleState.detached){hidden=true;_lock();}}
  @override void dispose(){WidgetsBinding.instance.removeObserver(this);AuthApi.sessionEnded.removeListener(_lock);revision++;input.dispose();super.dispose();}
  Future<void> _run(Future<void> Function(int) fn)async{
    if(!active||busy)return;final r=revision;setState((){busy=true;error=null;});
    try{await fn(r);}catch(_){if(active&&r==revision)setState(()=>error='Support request unavailable. Check your connection and retry.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> _load(int r,{bool more=false})async{
    final data=await AuthApi.supportChatR182(before:more?next:null);check(r);
    final list=data['cases'];if(list is! List||list.length>20)throw const FormatException('Invalid support cases');
    final rows=list.map((e)=>Map<String,dynamic>.from(e as Map)).toList();
    if(rows.any((e)=>e['id'] is! int||e['resolved'] is! bool))throw const FormatException('Invalid case');
    setState((){cases=more?[...cases,...rows]:rows;next=data['next'] as int?;thread=null;});
  }
  Future<void> _open(int id,int r)async{
    final data=await AuthApi.supportChatR182(ticket:id);check(r);
    if(data['id']!=id||data['messages'] is! List||(data['messages'] as List).length>101)throw const FormatException('Invalid thread');
    setState(()=>thread=data);
  }
  Future<void> _send(int r)async{
    final body=input.text.trim();if(body.length<10||body.length>1500){setState(()=>error='Describe the issue in 10–1500 characters.');return;}
    final id=thread?['id'] as int?;
    final fp='${id??topic}:$body';if(fp!=fingerprint){requestId=AuthApi.newIdempotencyKey();fingerprint=fp;}
    final result=await AuthApi.supportChatR182(action:id==null?{'action':'start','topic':topic,'message':body}:{'action':'reply','ticket':id,'message':body},idempotencyKey:requestId);check(r);
    final target=result['id'];if(target is! int)throw const FormatException('Invalid support receipt');
    await _open(target,r);check(r);input.clear();requestId=null;fingerprint=null;
  }
  Future<void> _escalate(int r)async{final id=thread?['id'];if(id is! int)return;await AuthApi.supportChatR182(action:{'action':'escalate','ticket':id});check(r);await _open(id,r);}
  Future<void> _lifecycle(int r,String action)async{final id=thread?['id'];if(id is! int)return;final ok=await showDialog<bool>(context:context,builder:(context)=>AlertDialog(title:Text(action=='resolve'?'Confirm issue resolved?':'Reopen this case?'),content:Text(action=='resolve'?'Confirm that you no longer need help with this issue. You can reopen it later.':'Request human review of this support case.'),actions:[TextButton(onPressed:()=>Navigator.pop(context,false),child:const Text('Cancel')),TextButton(onPressed:()=>Navigator.pop(context,true),child:const Text('Confirm'))]));check(r);if(ok!=true)return;await AuthApi.supportChatR182(action:{'action':action,'ticket':id},idempotencyKey:AuthApi.newIdempotencyKey());check(r);await _open(id,r);}
  Future<void> _optionalHelp(int r)async{final id=thread?['id'];if(id is! int)return;final feature=await showDialog<String>(context:context,builder:(context)=>SimpleDialog(title:const Text('Request optional public feature guidance?'),children:[const Padding(padding:EdgeInsets.all(12),child:Text('Only the selected public feature guidance is used, never your ticket text. Human support remains available.')),for(final e in const {'planning':'Planning','notes':'Smart Notes','timetable':'Timetable','report':'Weekly Report','circles':'Study Circles'}.entries)SimpleDialogOption(onPressed:()=>Navigator.pop(context,e.key),child:Text(e.value)),SimpleDialogOption(onPressed:()=>Navigator.pop(context),child:const Text('Cancel'))]));check(r);if(feature==null)return;await AuthApi.supportChatR182(action:{'action':'optional_help','ticket':id,'feature':feature,'consent':true},idempotencyKey:AuthApi.newIdempotencyKey());check(r);await _open(id,r);}
  @override Widget build(BuildContext context){
    if(!active)return const Scaffold(body:Center(child:Text('Sign in again to open private support.')));
    final t=thread;
    return Scaffold(appBar:AppBar(title:const Text('Chat Support'),bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:Align(alignment:Alignment.centerRight,child:const FeatureHelpM01(feature:'Chat Support',steps:['Open or start your private support thread.','Describe your issue and review the reply.','Request human support if you need it.']))),actions:[IconButton(tooltip:'Refresh',onPressed:busy?null:()=>_run((r)=>t==null?_load(r):_open(t['id'] as int,r)),icon:const Icon(Icons.refresh))]),body:ListView(padding:const EdgeInsets.all(16),children:[
      const Text('Free for every student. Do not share passwords, verification codes or bank details. Human help is available; replies may take time. Automated guidance reflects recorded evidence at the time it was provided, not a payment receipt or resolution.'),
      if(busy)const LinearProgressIndicator(),if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
      if(t==null)...[const SizedBox(height:12),Text('Your cases',style:Theme.of(context).textTheme.titleMedium),for(final c in cases)ListTile(title:Text('Case #${c['id']} · ${c['category']}'),subtitle:Text(c['resolved']==true?'Closed':c['escalated_at']!=null?'Human review requested':'Open'),onTap:busy?null:()=>_run((r)=>_open(c['id'] as int,r))),if(next!=null)TextButton(onPressed:busy?null:()=>_run((r)=>_load(r,more:true)),child:const Text('More cases')),const Divider(),DropdownButtonFormField<String>(initialValue:topic,isExpanded:true,items:topics.entries.map((e)=>DropdownMenuItem(value:e.key,child:Text(e.value))).toList(),onChanged:busy?null:(v)=>setState(()=>topic=v??'feature_help'),decoration:const InputDecoration(labelText:'New support request'))]
      else ...[TextButton(onPressed:busy?null:()=>_run(_load),child:const Text('Back to cases')),Text('Case #${t['id']} · ${t['resolved']==true?'Closed':t['escalated_at']!=null?'Human review requested':'Open'}'),for(final row in (t['messages'] as List))Card(child:Padding(padding:const EdgeInsets.all(12),child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(row['source']=='student'?'You':row['source']=='automated'?'Automated support':'Human support',style:Theme.of(context).textTheme.labelMedium),SelectableText(row['body'] as String),if(row['created_at'] is String)Text(row['created_at'] as String,style:Theme.of(context).textTheme.bodySmall)]))),if(t['resolved']!=true)OutlinedButton(onPressed:busy?null:()=>_run(_escalate),child:const Text('Request human assistance')),OutlinedButton(onPressed:busy?null:()=>_run((r)=>_lifecycle(r,t['resolved']==true?'reopen':'resolve')),child:Text(t['resolved']==true?'Reopen and request human review':'Confirm my issue is resolved')),if(t['optional_feature_help']==true)OutlinedButton(onPressed:busy?null:()=>_run(_optionalHelp),child:const Text('Request optional feature guidance'))],
      if(t==null||t['resolved']!=true)...[TextField(controller:input,minLines:2,maxLines:5,maxLength:1500,enabled:!busy,decoration:const InputDecoration(labelText:'Describe your issue')),FilledButton(onPressed:busy?null:()=>_run(_send),child:Text(t==null?'Start support chat':'Send reply'))]
    ]));
  }
}
