import '../widgets/study_visual_m08.dart';
import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';
import 'package:url_launcher/url_launcher.dart';
import '../services/auth_api.dart';
import '../services/api_endpoint_policy.dart';
import 'server_export055.dart';
import 'optional_consents055n.dart';
import 'campus_network050.dart';

class CampusPrivacy054 extends StatefulWidget {
  const CampusPrivacy054({super.key});
  @override State<CampusPrivacy054> createState()=>_CampusPrivacy054State();
}
class _CampusPrivacy054State extends State<CampusPrivacy054> {
  final account=AuthApi.account?['id']?.toString();
  final session=AuthApi.sessionGeneration;
  final detail=TextEditingController();
  final kinds=const {'data_access':'Request data access','data_correction':'Request a correction','account_deletion':'Request account deletion','privacy_complaint':'Privacy concern','copyright':'Copyright complaint','appeal':'Appeal a decision','safeguarding':'Safeguarding concern'};
  String kind='data_access';int? appealOf;List<Map<String,dynamic>> rows=[];String? message;bool busy=false;
  bool get same=>account!=null&&account==AuthApi.account?['id']?.toString()&&session==AuthApi.sessionGeneration;
  @override void initState(){super.initState();load();}
  Future<void> load() async {try{final data=await AuthApi.cwic('privacy/requests/');if(mounted&&same)setState(()=>rows=(data['results'] as List).whereType<Map>().map((r)=>Map<String,dynamic>.from(r)).toList());}catch(_){if(mounted)setState(()=>message='Unable to load your requests. Reconnect to try again.');}}
  Future<void> submit() async {if(busy||!same||detail.text.trim().isEmpty)return;setState(()=>busy=true);try{await AuthApi.cwic('privacy/requests/',method:'POST',data:{'kind':kind,'detail':detail.text.trim(),if(kind=='appeal'&&appealOf!=null)'appeal_of':appealOf});if(!mounted||!same)return;detail.clear();setState((){appealOf=null;message='Request received for review. Account deletion is not immediate.';});await load();}catch(_){if(mounted)setState(()=>message='Request could not be sent. Please retry.');}finally{if(mounted)setState(()=>busy=false);}}
  bool canWithdraw(Map<String,dynamic> row)=>row['status']=='pending'&&const {'data_access','data_correction','account_deletion','privacy_complaint','appeal'}.contains(row['kind']);
  Future<void> openLegalPage(String path) async {
    try {
      final origin = ApiEndpointPolicy.validate(AuthApi.base, releaseMode: !kDebugMode);
      final uri = origin.replace(path: path);
      final opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!opened) throw StateError('Browser could not open the policy page.');
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Unable to open the policy page. Check your connection and try again.')),
      );
    }
  }
  Future<void> withdraw(Map<String,dynamic> row) async {
    if(busy||!same||!canWithdraw(row))return;
    final generation=AuthApi.sessionGeneration;
    final confirmed=await showDialog<bool>(context:context,builder:(c)=>AlertDialog(title: const Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [Text("Withdraw this request?"), SizedBox.shrink()]),content:const Text('This closes your pending request without deleting records. You can submit a new request later.'),actions:[TextButton(onPressed:()=>Navigator.pop(c,false),child:const Text('Keep request')),FilledButton(onPressed:()=>Navigator.pop(c,true),child:const Text('Withdraw'))]));
    if(!mounted||!same||busy||confirmed!=true||generation!=AuthApi.sessionGeneration)return;
    setState(()=>busy=true);
    try {await AuthApi.cwic('privacy/requests/',method:'POST',data:{'action':'withdraw','id':row['id']});if(mounted&&same&&generation==AuthApi.sessionGeneration){setState(()=>message='Pending request withdrawn. No data was deleted.');await load();}}
    catch(_){if(mounted&&same&&generation==AuthApi.sessionGeneration)setState(()=>message='Unable to withdraw. The request may already be under review.');}
    finally{if(mounted&&same&&generation==AuthApi.sessionGeneration)setState(()=>busy=false);}
  }
  @override void dispose(){detail.dispose();super.dispose();}
  @override Widget build(BuildContext context)=>Scaffold(appBar:AppBar(title:const Text('Privacy and rights')),body:!same?const Center(child:Text('Sign in again.')):ListView(padding:const EdgeInsets.all(16),children:[const StudyHeroM08(title: 'Your privacy, your choices', subtitle: 'Review your rights, published policies and privacy requests.', icon: Icons.privacy_tip_outlined, eyebrow: 'ACCOUNT PRIVACY'),const SizedBox(height:12),const Text('Your private academic records stay on your device by default. Export an encrypted backup before deleting your account or clearing app data. Do not include passwords, payment secrets or private documents in a request.'),TextButton(onPressed:busy?null:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const ServerExport055())),child:const Text('Export selected server account data')),if(AuthApi.onlineSessionVerified)ListTile(leading:const Icon(Icons.privacy_tip_outlined),title:const Text('Optional privacy consent'),onTap:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const OptionalConsents055n()))),ListTile(leading:const Icon(Icons.privacy_tip_outlined),title:const Text('Privacy Policy'),subtitle:const Text('How Campus Walk handles your information'),onTap:()=>openLegalPage('/privacy/')),ListTile(leading:const Icon(Icons.policy_outlined),title:const Text('Terms of Service'),subtitle:const Text('Rules for using Campus Walk'),onTap:()=>openLegalPage('/terms/')),if(AuthApi.canOpenCwic('notices/')) ListTile(leading:const Icon(Icons.info_outline),title:const Text('Current contextual notices'),onTap:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const CampusFeedScreen(path:'notices/',title:'Current contextual notices')))),ListTile(leading:const Icon(Icons.fact_check_outlined),title:const Text('Published policies and acknowledgements'),subtitle:const Text('Read current versions and record acknowledgement'),onTap:()=>Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>const CampusFeedScreen(path:'policies/',title:'Published policies')))),DropdownButtonFormField<String>(initialValue:kind,items:[for(final entry in kinds.entries)DropdownMenuItem(value:entry.key,child:Text(entry.value))],onChanged:busy?null:(v)=>setState((){kind=v??kind;appealOf=null;})),if(kind=='appeal')... [const Text('Link a reviewed decision when available. For other decisions, describe the reference in your request.'),DropdownButtonFormField<int>(key:ValueKey(appealOf),isExpanded:true,initialValue:appealOf,items:[const DropdownMenuItem<int>(value:null,child:Text('Other decision / no link')),for(final row in rows)if(row['id'] is int&&row['status']=='reviewed'&&const {'data_access','data_correction','account_deletion','privacy_complaint','copyright','safeguarding'}.contains(row['kind']))DropdownMenuItem<int>(value:row['id'] as int,child:Text('#${row['id']} · ${kinds[row['kind']]??row['kind']}'))],onChanged:busy?null:(v)=>setState(()=>appealOf=v))],TextField(controller:detail,maxLength:1500,maxLines:4,decoration:const InputDecoration(labelText:'Describe your request')),FilledButton(onPressed:busy?null:submit,child:const Text('Submit for review')),if(message!=null)Text(message!),const Divider(),const Text('Your requests'),for(final row in rows)ListTile(title:Text(kinds[row['kind']]??row['kind'].toString()),subtitle:Text('${row['status']} · ${row['resolution']??''}${row['appeal_of_id']==null?'':' · Decision #${row['appeal_of_id']}'}'),trailing:canWithdraw(row)?TextButton(onPressed:busy?null:()=>withdraw(row),child:const Text('Withdraw')):null)]));
}
