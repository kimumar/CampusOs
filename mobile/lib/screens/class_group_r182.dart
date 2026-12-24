import 'package:flutter/material.dart';
import '../widgets/feature_help_m01.dart';
import 'package:flutter/services.dart';
import '../services/auth_api.dart';

/// Class membership is a separate audience, never verified registry authority.
class ClassGroupR182 extends StatefulWidget {
  const ClassGroupR182({super.key});
  @override State<ClassGroupR182> createState()=>_ClassGroupR182State();
}
class _ClassGroupR182State extends State<ClassGroupR182> with WidgetsBindingObserver {
  final epoch=AuthApi.sessionGeneration;
  final code=TextEditingController();
  final revokeId=TextEditingController();
  final adminEmail=TextEditingController();
  bool canPublish=true,canInvite=false;
  Map<String,dynamic>? state,preview,issued;
  List<Map<String,dynamic>> grants=[];
  String? reviewedToken,error;
  bool busy=false,hidden=false;
  bool get valid=>mounted&&!hidden&&epoch==AuthApi.sessionGeneration&&AuthApi.onlineSessionVerified&&AuthApi.canOpenCwic('connect/');
  @override void initState(){super.initState();WidgetsBinding.instance.addObserver(this);AuthApi.sessionEnded.addListener(clear);load();}
  void clear(){if(mounted)setState((){state=null;preview=null;issued=null;grants=[];reviewedToken=null;code.clear();revokeId.clear();adminEmail.clear();});}
  @override void didChangeAppLifecycleState(AppLifecycleState s){if(s==AppLifecycleState.resumed){hidden=false;if(valid)load();}else if(s==AppLifecycleState.paused||s==AppLifecycleState.hidden||s==AppLifecycleState.detached){hidden=true;clear();}}
  @override void dispose(){WidgetsBinding.instance.removeObserver(this);AuthApi.sessionEnded.removeListener(clear);code.dispose();revokeId.dispose();adminEmail.dispose();super.dispose();}
  Future<void> load() async {
    if(busy||!mounted)return;setState(()=>busy=true);
    try{await AuthApi.ensureOnline();if(!valid)return;
      final s=await AuthApi.cwic('connect/class-group/');
      final g=await AuthApi.cwic('connect/grants/');if(!valid)return;
      setState((){state=s;grants=(g['results'] as List? ?? []).whereType<Map>().map((e)=>Map<String,dynamic>.from(e)).toList();error=null;});
    }catch(_){if(mounted)setState(()=>error='Class access unavailable. Reconnect and retry.');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  String token(){final input=code.text.trim();if(RegExp(r'^[A-Za-z0-9_-]{43}$').hasMatch(input))return input;
    final link=Uri.tryParse(input);if(link!=null&&link.scheme=='https'&&link.path=='/app/class-invite/'&&RegExp(r'^[A-Za-z0-9_-]{43}$').hasMatch(link.fragment))return link.fragment;
    throw const FormatException('Invalid class invitation');}
  Future<void> run(String action,Map<String,dynamic> values) async {
    if(!valid||busy)return;setState((){busy=true;error=null;});bool reload=false;
    try{final r=await AuthApi.cwic('connect/class-group/',method:'POST',data:{'action':action,...values});if(!valid)return;
      setState((){if(action=='preview'){preview=r;reviewedToken=values['token'] as String;}else if(action=='issue'){issued=r;}else{preview=null;reviewedToken=null;issued=null;code.clear();adminEmail.clear();reload=true;}});
    }catch(_){if(valid)setState(()=>error='Invitation or class unavailable. Check your account and review again.');}
    finally{if(mounted)setState(()=>busy=false);}
    if(reload&&valid)await load();
  }
  List<String> selected()=>[if(canPublish)'announcements',if(canInvite)'invitations'];
  List<Map> adminRows(dynamic value)=>value is List?value.whereType<Map>().toList():[];
  void review(){try{run('preview',{'token':token()});}catch(_){setState(()=>error='Paste a valid invitation code or link.');}}
  String label(Map value)=>[value['institution'],value['department'],value['level']].map((v)=>v?.toString()??'').join(' · ');
  @override Widget build(BuildContext context){final group=state?['group'];
    if(!valid)return Scaffold(appBar:AppBar(title:const Text('Class group'),bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:Align(alignment:Alignment.centerRight,child:const FeatureHelpM01(feature:'Class group',steps:['Verify your current class access.','Review the group or join an eligible group.','Use the available group actions and respect classmates’ privacy.'])))),body:Center(child:TextButton(onPressed:busy?null:load,child:const Text('Verify online class access'))));
    return Scaffold(appBar:AppBar(title:const Text('Class group'),bottom:PreferredSize(preferredSize:Size.fromHeight(FeatureHelpM01.barHeight(context)),child:Align(alignment:Alignment.centerRight,child:const FeatureHelpM01(feature:'Class group',steps:['Verify your current class access.','Review the group or join an eligible group.','Use the available group actions and respect classmates’ privacy.'])))),body:ListView(padding:const EdgeInsets.all(16),children:[
      const Text('Joining a group does not change your academic registry, institution preference or publishing rights.'),
      if(group is Map) ...[ListTile(title:const Text('Current class audience'),subtitle:Text(label(group))),if(state?['explicit_membership']==true)OutlinedButton(onPressed:busy?null:()=>run('leave',{}),child:const Text('Leave joined group'))],
      if(group==null)Text(state?['audience_unavailable']==true?'Class access is paused for this institution.':'No class group joined.'),
      if(group==null&&state?['explicit_membership']==true)OutlinedButton(onPressed:busy?null:()=>run('leave',{}),child:const Text('Leave joined group')),
      TextField(controller:code,maxLength:300,enabled:!busy,decoration:const InputDecoration(labelText:'Invitation code or link'),onChanged:(_)=>setState((){preview=null;reviewedToken=null;})),
      FilledButton(onPressed:busy?null:review,child:const Text('Review invitation')),
      if(preview!=null&&reviewedToken!=null)...[Text(label(preview!)),Text('Expires ${preview!['expires_at']}'),FilledButton(onPressed:busy?null:()=>run('join',{'token':reviewedToken,'confirmed':true,'review':preview!['review']}),child:const Text('Confirm and join class'))],
      for(final g in grants.where((g)=>g['permissions'] is List && (g['permissions'] as List).contains('invitations')))OutlinedButton(onPressed:busy?null:()=>run('issue',{'grant_id':g['id']}),child:Text('Create class invitation · ${g['level']}')),
      if(issued!=null)...[Text('Invitation ${issued!['id']} · expires ${issued!['expires_at']}'),SelectableText('${issued!['token']}'),TextButton(onPressed:()=>Clipboard.setData(ClipboardData(text:'${issued!['token']}')),child:const Text('Copy invitation code'))],
      if(grants.isNotEmpty)...[TextField(controller:revokeId,keyboardType:TextInputType.number,decoration:const InputDecoration(labelText:'Invitation number to revoke')),OutlinedButton(onPressed:busy?null:(){final n=int.tryParse(revokeId.text);if(n!=null)run('revoke',{'id':n});},child:const Text('Revoke invitation'))],
      for(final invitation in adminRows((state?['administration'] as Map?)?['invitations'])) ...[
        const Text('Class administrator appointment'),
        Text('Permissions: ${(invitation['permissions'] as List).join(', ')}. Expires ${invitation['invite_expires_at']}'),
        FilledButton(onPressed:busy?null:()=>run('appointment_respond',{'id':invitation['id'],'accept':true,'permissions':invitation['permissions']}),child:const Text('Accept appointment')),
        OutlinedButton(onPressed:busy?null:()=>run('appointment_respond',{'id':invitation['id'],'accept':false,'permissions':invitation['permissions']}),child:const Text('Decline')),
      ],
      if((state?['administration'] as Map?)?['principal']==true)...[
        const Text('Class administrators'),
        const Text('Invite a verified same-class student. At most two additional positions including pending invitations.'),
        TextField(controller:adminEmail,enabled:!busy,maxLength:254,keyboardType:TextInputType.emailAddress,decoration:const InputDecoration(labelText:'Classmate account email')),
        CheckboxListTile(value:canPublish,onChanged:busy?null:(v)=>setState(()=>canPublish=v??false),title:const Text('Publish announcements')),
        CheckboxListTile(value:canInvite,onChanged:busy?null:(v)=>setState(()=>canInvite=v??false),title:const Text('Create class invitations')),
        FilledButton(onPressed:busy||selected().isEmpty?null:()=>run('appoint',{'email':adminEmail.text.trim(),'permissions':selected()}),child:const Text('Invite administrator')),
        for(final appointment in adminRows((state?['administration'] as Map?)?['appointments'])) ...[
          Text("${appointment['email']} · ${appointment['status']} · ${(appointment['permissions'] as List).join(', ')}"),
          OutlinedButton(onPressed:busy||selected().isEmpty?null:()=>run('appointment_permissions',{'id':appointment['id'],'permissions':selected()}),child:const Text('Apply selected permissions')),
          OutlinedButton(onPressed:busy?null:()=>run('appointment_revoke',{'id':appointment['id']}),child:const Text('Revoke appointment')),
        ],
      ],
      if(error!=null)Text(error!),if(busy)const LinearProgressIndicator(),
    ]));
  }
}
